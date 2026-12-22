"""D3. Varredura retrospectiva dos scores nativos locais da validação v1.2."""
import argparse
import csv
import hashlib
import io
import json
import math
import sys
from pathlib import Path

if __name__ == "__main__" and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.audit_sca_d1 import (
    MODELS, PINS, ROOT, TARGET, check_config, digest, float32, read_json, require,
)
from src.politica_credito import Solicitacao, avaliar_corte, carregar_limites, em_centavos

DESTINO = ROOT / "docs/sprint-01"
ARQUIVO = "predictions_validation.csv"
CODIGO = ("scripts/avaliar_cortes_d3.py", "scripts/audit_sca_d1.py", "src/politica_credito.py")
VOLUME = {"retencao_quantidade", "retencao_valor"}
RISCO = {"taxa_default", "exposicao_default"}


def ler_validacao(raiz, pins):
    """Verifica os mesmos bytes que serão interpretados. A origem é fixa."""
    arquivo = raiz / "comparison_v1_2" / "results" / ARQUIVO
    dados = arquivo.read_bytes()
    require(hashlib.sha256(dados).hexdigest() == pins["results"][ARQUIVO],
            "SHA-256 da validação local diverge da D1")
    linhas = csv.DictReader(io.StringIO(dados.decode("utf-8-sig"), newline=""))
    carteiras = {modelo: [] for modelo in MODELS}
    for linha in linhas:
        require(linha[TARGET] in ("0", "1"), "Rótulo inválido")
        valor = em_centavos(linha["requested_amount"])
        for modelo in MODELS:
            # Recuperar a precisão original antes de calcular o sucessor em float64.
            score = float32(linha[modelo]) if modelo == "XGBoost" else float(linha[modelo])
            carteiras[modelo].append(Solicitacao(
                linha["application_id"], valor, int(linha[TARGET]), score))
    return carteiras


def cortes(carteira):
    """Cada novo ponto acrescenta um grupo de empates, sem consultar os rótulos."""
    scores = {s.score for s in carteira}
    require(scores and all(s is not None and 0 <= s <= 1 for s in scores),
            "A varredura exige scores completos e válidos")
    yield 0.0
    for score in sorted(scores):
        yield math.nextafter(score, math.inf)


def taxa(valor):
    # Valores decimais apenas para leitura. As decisões da D2 usam frações exatas.
    return "" if valor is None else f"{float(valor):.10f}"


def varrer(modelo, carteira, limites):
    for indice, corte in enumerate(cortes(carteira)):
        r = avaliar_corte(carteira, corte, limites=limites)
        yield {
            "modelo": modelo, "indice": indice, "corte": repr(corte),
            "score": "nativo_nao_calibrado",
            "elegiveis": r.elegiveis, "total_centavos": r.total_centavos,
            "retidas": r.retidas, "retido_centavos": r.retido_centavos,
            "defaults_retidos": r.defaults_retidos,
            "exposicao_default_centavos": r.exposicao_default_centavos,
            "taxa_default": taxa(r.taxa_default),
            "parcela_em_default": taxa(r.parcela_em_default),
            "passa_volume": int(not VOLUME.intersection(r.falhas)),
            "passa_volume_e_risco": int(r.atende_d2),
            "falhas": "|".join(r.falhas) or "OK",
        }


def resumir(linhas):
    """Separa falhas sobrepostas de motivos exclusivos após os dois pisos."""
    falhas = [set(l["falhas"].split("|")) for l in linhas]
    grupos = [f & RISCO for f, l in zip(falhas, linhas) if l["passa_volume"]]
    return {
        "modelo": linhas[0]["modelo"], "cortes": len(linhas),
        **{"falha_" + chave: sum(chave in f for f in falhas)
           for chave in ("retencao_quantidade", "retencao_valor", "sem_retidas",
                         "taxa_default", "exposicao_default")},
        "excluidos_por_volume": len(linhas) - len(grupos),
        "passam_volume": len(grupos),
        "apos_volume_so_taxa": grupos.count({"taxa_default"}),
        "apos_volume_so_exposicao": grupos.count({"exposicao_default"}),
        "apos_volume_ambos": grupos.count(RISCO),
        "passam_volume_e_risco": sum(l["passa_volume_e_risco"] for l in linhas),
    }


def csv_bytes(linhas):
    destino = io.StringIO(newline="")
    writer = csv.DictWriter(destino, fieldnames=list(linhas[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(linhas)
    return destino.getvalue().encode("utf-8")


def gerar(raiz):
    pins = read_json(PINS)
    check_config(pins)
    limites = carregar_limites()
    matriz, exclusoes = [], []
    for modelo, carteira in ler_validacao(raiz, pins).items():
        linhas = list(varrer(modelo, carteira, limites))
        final = linhas[-1]
        require((final["retidas"], final["retido_centavos"], final["defaults_retidos"])
                == (88, 52_015_008, 9), "Totais diferentes dos validados na D1")
        matriz.extend(linhas)
        exclusoes.append(resumir(linhas))

    arquivos = {"d3_cortes.csv": csv_bytes(matriz), "d3_exclusoes.csv": csv_bytes(exclusoes)}
    manifesto = {
        "versao": "SCA-S01-D3-v1", "experimento": pins["experiment"],
        "contrato": "SCA-POL-001 v1.0", "contrato_sha256": pins["config"]["policy_contract.json"],
        "entrada": "comparison_v1_2/results/" + ARQUIVO,
        "entrada_sha256": pins["results"][ARQUIVO],
        "codigo_sha256": {nome: digest(ROOT / nome) for nome in CODIGO},
        "saidas_sha256": {nome: hashlib.sha256(dados).hexdigest() for nome, dados in arquivos.items()},
        "regra": "score < corte", "score": "nativo_nao_calibrado",
        "precisao": "XGBoost float32, LR e RF float64, nextafter em float64",
        "holdout_lido": False, "pares": len(matriz),
        "passam_volume": sum(l["passa_volume"] for l in matriz),
        "passam_volume_e_risco": sum(l["passa_volume_e_risco"] for l in matriz),
    }
    arquivos["d3_manifest.json"] = (json.dumps(
        manifesto, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")
    return arquivos


def executar(raiz, saida=None):
    arquivos = gerar(raiz)
    if saida is None:
        for nome, dados in arquivos.items():
            require((DESTINO / nome).read_bytes() == dados, f"Divergência em {nome}")
    else:
        require(not saida.resolve().is_relative_to(raiz.resolve()),
                "Use um destino fora da origem do experimento")
        saida.mkdir(parents=True, exist_ok=True)
        require(not any((saida / nome).exists() for nome in arquivos),
                "Saída existente. Escolha uma pasta nova para preservar as evidências")
        for nome, dados in arquivos.items():
            with (saida / nome).open("xb") as destino:
                destino.write(dados)
    return arquivos["d3_exclusoes.csv"].decode("utf-8")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--source", type=Path, required=True, help="Raiz dos pacotes da D1")
    cli.add_argument("--output", type=Path, help="Sem este argumento, verifica os arquivos publicados")
    args = cli.parse_args()
    try:
        print(executar(args.source, args.output), end="")
    except (ValueError, OSError, KeyError, csv.Error) as exc:
        cli.exit(1, f"D3 falhou: {exc}\n")
