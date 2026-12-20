"""Regras retrospectivas de volume e risco do exercício SCA-POL-001."""
import json
import math
from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from pathlib import Path

CONTRATO = Path(__file__).resolve().parents[1] / "config/sca/policy_contract.json"


def _proporcao(valor) -> Fraction:
    """Preserva frações exatas e aceita os decimais do exercício inicial."""
    taxa = valor if isinstance(valor, Fraction) else Fraction(str(valor))
    if not 0 <= taxa <= 1:
        raise ValueError("Proporção fora do intervalo de 0 a 1")
    return taxa


@dataclass(frozen=True)
class Limites:
    min_quantidade: Fraction
    min_valor: Fraction
    max_default: Fraction
    max_exposicao: Fraction

    def minimos(self, quantidade: int, valor_centavos: int) -> tuple[int, int]:
        if any(type(n) is not int or n <= 0 for n in (quantidade, valor_centavos)):
            raise ValueError("Quantidade e valor em centavos devem ser inteiros positivos")
        return (
            math.ceil(quantidade * self.min_quantidade),
            math.ceil(valor_centavos * self.min_valor),
        )


def carregar_limites(caminho: Path = CONTRATO) -> Limites:
    dados = json.loads(caminho.read_text(encoding="utf-8"), parse_float=Decimal)
    if (dados["contract_id"], dados["version"]) != ("SCA-POL-001", "1.0"):
        raise ValueError("Versão de contrato incompatível")
    regras = dados["constraints"]
    if regras["requested_amount_minor_unit"] != Decimal("0.01"):
        raise ValueError("O contrato precisa usar centavos")
    return Limites(
        _proporcao(regras["minimum_retention_count"]),
        _proporcao(regras["minimum_retention_requested_amount"]),
        _proporcao(regras["maximum_default_rate_count"]),
        _proporcao(regras["maximum_default_exposure_share_of_retained_ead"]),
    )


def em_centavos(valor: str | Decimal) -> int:
    """Converte o valor original do CSV, por exemplo '130.25', sem arredondar."""
    if not isinstance(valor, (str, Decimal)):
        raise ValueError("Informe o valor original como texto ou Decimal")
    try:
        numero = Decimal(valor)
    except InvalidOperation as erro:
        raise ValueError("Valor monetário inválido") from erro
    if not numero.is_finite() or numero <= 0:
        raise ValueError("Valor deve ser finito e positivo")
    centavos = Fraction(numero) * 100
    if centavos.denominator != 1:
        raise ValueError("Fração de centavo")
    return int(centavos)


def atende_retencao(retencao_quantidade, retencao_valor, *, limites=None) -> bool:
    """As duas retenções são calculadas sobre a carteira elegível original."""
    if limites is None:
        limites = carregar_limites()
    quantidade = _proporcao(retencao_quantidade)
    valor = _proporcao(retencao_valor)
    return quantidade >= limites.min_quantidade and valor >= limites.min_valor


@dataclass(frozen=True)
class Solicitacao:
    application_id: str
    valor_centavos: int
    default: int
    score: float | None


@dataclass(frozen=True)
class Resultado:
    elegiveis: int
    total_centavos: int
    retidas: int
    retido_centavos: int
    defaults_retidos: int
    exposicao_default_centavos: int
    sem_score: int
    taxa_default: Fraction | None
    parcela_em_default: Fraction | None
    falhas: tuple[str, ...]

    @property
    def atende_d2(self) -> bool:
        """Apenas completude, retenção e risco histórico. Não aprova um modelo."""
        return not self.falhas


def avaliar_corte(solicitacoes: Iterable[Solicitacao], corte: float,
                  *, limites: Limites | None = None) -> Resultado:
    """Avalia um corte global. O rótulo só é usado depois da decisão."""
    if limites is None:
        limites = carregar_limites()
    # O contrato admite o sucessor de 1 para representar o extremo de manter todas.
    if type(corte) not in (int, float) or not 0 <= corte <= math.nextafter(1.0, math.inf):
        raise ValueError("Corte inválido")

    ids = set()
    total = retidas = retido = defaults = exposicao = ausentes = 0
    for item in solicitacoes:
        if not isinstance(item.application_id, str) or not item.application_id.strip():
            raise ValueError("ID ausente")
        if item.application_id in ids:
            raise ValueError("ID duplicado")
        if type(item.valor_centavos) is not int or item.valor_centavos <= 0:
            raise ValueError("Valor em centavos deve ser um inteiro positivo")
        if type(item.default) is not int or item.default not in (0, 1):
            raise ValueError("Default deve ser 0 ou 1")

        # Contar antes da abstenção evita inflar os percentuais de retenção.
        ids.add(item.application_id)
        total += item.valor_centavos
        score = item.score
        if score is None or (isinstance(score, float) and math.isnan(score)):
            ausentes += 1
            continue
        if type(score) not in (int, float) or not 0 <= score <= 1:
            raise ValueError("Score inválido")
        if score < corte:
            retidas += 1
            retido += item.valor_centavos
            defaults += item.default
            exposicao += item.default * item.valor_centavos

    n = len(ids)
    min_qtd, min_valor = limites.minimos(n, total)
    falhas = []
    if ausentes:
        falhas.append("score_ausente")
    if not atende_retencao(Fraction(retidas, n), Fraction(retido, total), limites=limites):
        if retidas < min_qtd:
            falhas.append("retencao_quantidade")
        if retido < min_valor:
            falhas.append("retencao_valor")

    taxa = parcela = None
    if retidas == 0:
        falhas.append("sem_retidas")
    else:
        taxa = Fraction(defaults, retidas)
        parcela = Fraction(exposicao, retido)
        if taxa > limites.max_default:
            falhas.append("taxa_default")
        if parcela > limites.max_exposicao:
            falhas.append("exposicao_default")

    return Resultado(n, total, retidas, retido, defaults, exposicao, ausentes,
                     taxa, parcela, tuple(falhas))
