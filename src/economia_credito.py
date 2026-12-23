"""Economia simulada em 90 dias com rótulos históricos. Valores na unidade da fonte."""
from dataclasses import dataclass
from decimal import Decimal
from typing import Optional


@dataclass(frozen=True)
class Carteira:
    quantidade: int
    defaults: int
    valor: Decimal
    em_default: Decimal

    def __post_init__(self):
        if not (0 <= self.defaults <= self.quantidade and 0 <= self.em_default <= self.valor):
            raise ValueError("Quantidade ou exposição inconsistente")
        if ((self.defaults == 0) != (self.em_default == 0)
                or (self.quantidade == self.defaults) != (self.valor == self.em_default)):
            raise ValueError("Contagens e valores por classe incompatíveis")

    @property
    def adimplente(self):
        return self.valor - self.em_default

    def recusadas(self, retidas):
        return Carteira(self.quantidade - retidas.quantidade, self.defaults - retidas.defaults,
                        self.valor - retidas.valor, self.em_default - retidas.em_default)


@dataclass(frozen=True)
class Cenario:
    nome: str
    margem: Decimal
    lgd: Decimal
    ganho_minimo: Decimal
    teto_perda: Optional[Decimal]
    exige_contribuicao_positiva: bool


def cenarios(contrato):
    """Somente os dois cenários de decisão da D4, com regras fixas de SCA-POL-001."""
    regras = contrato["constraints"]
    opcoes = {c["id"]: c for c in contrato["economics"]["scenarios"]}
    base, adverso = opcoes["base"], opcoes["adverse"]
    if not (adverso["require_nonnegative_label_based_contribution"]
            and adverso["require_nonnegative_label_based_gain_vs_retain_all"]):
        raise ValueError("Regras adversas incompatíveis")
    return (
        Cenario("base", base["margin"], base["lgd"],
                regras["minimum_incremental_contribution_fraction_of_all_eligible_ead"],
                regras["maximum_loss_rate_of_retained_ead_at_base_lgd"],
                regras["require_positive_base_contribution"]),
        Cenario("adverso", adverso["margin"], adverso["lgd"], Decimal(0), None, False),
    )


def avaliar(original: Carteira, retidas: Carteira, cenario: Cenario) -> dict:
    """Os custos FN/FP explicam a contribuição. Nunca debitá-los duas vezes."""
    if original.valor <= 0:
        raise ValueError("Exposição original deve ser positiva")
    recusadas = original.recusadas(retidas)
    margem, lgd = cenario.margem, cenario.lgd
    referencia = original.adimplente * margem - original.em_default * lgd
    margem_retida = retidas.adimplente * margem
    custo_fn = retidas.em_default * lgd
    custo_fp = recusadas.adimplente * margem
    perda_evitada = recusadas.em_default * lgd
    contribuicao = margem_retida - custo_fn
    ganho = contribuicao - referencia

    if ganho != perda_evitada - custo_fp:
        raise ArithmeticError("Ganho não conciliado com perdas evitadas e margens recusadas")
    if contribuicao != original.adimplente * margem - custo_fn - custo_fp:
        raise ArithmeticError("Contribuição não conciliada com custos FN e FP")
    if original == retidas and ganho != 0:
        raise ArithmeticError("Ganho diferente de zero na referência")

    # Comparar sem dividir ou arredondar. Os denominadores das duas regras diferem.
    passa_contrib = (contribuicao > 0 if cenario.exige_contribuicao_positiva
                     else contribuicao >= 0)
    passa_ganho = ganho >= original.valor * cenario.ganho_minimo
    passa_perda = None
    if cenario.teto_perda is not None:
        passa_perda = retidas.valor > 0 and custo_fn <= retidas.valor * cenario.teto_perda
    return {
        "cenario": cenario.nome, "margem_90d": margem, "lgd": lgd,
        "retidas": retidas.quantidade, "valor_retido": retidas.valor,
        "fn": retidas.defaults, "fp": recusadas.quantidade - recusadas.defaults,
        "exposicao_fn": retidas.em_default, "exposicao_fp": recusadas.adimplente,
        "margem_retida": margem_retida, "custo_fn": custo_fn, "custo_fp": custo_fp,
        "perda_evitada": perda_evitada, "contribuicao": contribuicao,
        "contribuicao_integral": referencia, "ganho": ganho,
        "ganho_sobre_total": ganho / original.valor,
        "perda_sobre_retido": custo_fn / retidas.valor if retidas.valor else None,
        "passa_contribuicao": int(passa_contrib), "passa_ganho": int(passa_ganho),
        "passa_perda": int(passa_perda) if passa_perda is not None else None,
        "passa_economia_cenario": int(passa_contrib and passa_ganho and passa_perda is not False),
    }
