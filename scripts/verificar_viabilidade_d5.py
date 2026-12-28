"""D5. Reproduz o parecer da Sprint 01 somente com os agregados publicados."""
import argparse
import csv
import io
import json
import sys
from decimal import Decimal
from pathlib import Path

if __name__ == "__main__" and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import avaliar_economia_d4 as d4
from scripts.audit_sca_d1 import MODELS, require

SHA_D4 = "0b8be3460e5ec238dc9799b78b5862cc17aab82c27870081664948f52160151c"
SAIDA = d4.PASTA / "d5_decisao.json"


def chave(linha):
    return linha["modelo"], int(linha["indice"])


def indexar(cortes, economias):
    """Aceita um único par base/adverso para cada decisão da D3."""
    pares = {chave(c): {} for c in cortes}
    require(len(pares) == len(cortes) > 0, "Matriz vazia ou corte duplicado")
    for r in economias:
        k, nome = chave(r), r["cenario"]
        require(k in pares and nome in ("base", "adverso"), "Chave ou cenário desconhecido")
        require(nome not in pares[k], "Cenário duplicado")
        pares[k][nome] = r
    for c in cortes:
        dados = pares[chave(c)]
        require(len(dados) == 2, "Cenário ausente")
        for r in dados.values():
            require(all(r[k] == c[k] for k in (
                "corte", "retidas", "passa_volume", "passa_volume_e_risco"))
                and r["fn"] == c["defaults_retidos"]
                and Decimal(r["valor_retido"]) * 100 == int(c["retido_centavos"])
                and Decimal(r["exposicao_fn"]) * 100 == int(c["exposicao_default_centavos"]),
                "Decisão diferente entre D3 e D4")
    return pares


def diagnostico(c, dados, regras):
    """Aplica as restrições aos valores exatos. Nunca usa as taxas formatadas."""
    n, valor, eventos, exposicao = (int(c[k]) for k in (
        "retidas", "retido_centavos", "defaults_retidos", "exposicao_default_centavos"))
    total = int(c["total_centavos"])
    volume = (n >= int(c["elegiveis"]) * regras["minimum_retention_count"]
              and valor >= total * regras["minimum_retention_requested_amount"])
    taxa = n > 0 and eventos <= n * regras["maximum_default_rate_count"]
    parcela = (valor > 0 and exposicao <= valor *
               regras["maximum_default_exposure_share_of_retained_ead"])
    risco = volume and taxa and parcela
    require(c["passa_volume"] == str(int(volume))
            and c["passa_volume_e_risco"] == str(int(risco)), "Divergência nas regras da D3")

    base, adverso = dados["base"], dados["adverso"]
    # A D3 registra centavos. Os montantes da D4 estão em unidades monetárias.
    ok_base = (valor > 0 and Decimal(base["contribuicao"]) > 0
               and Decimal(base["ganho"]) * 100 >= total *
               regras["minimum_incremental_contribution_fraction_of_all_eligible_ead"]
               and Decimal(base["custo_fn"]) * 100 <= valor *
               regras["maximum_loss_rate_of_retained_ead_at_base_lgd"])
    ok_adverso = Decimal(adverso["contribuicao"]) >= 0 and Decimal(adverso["ganho"]) >= 0
    for r, ok in ((base, ok_base), (adverso, ok_adverso)):
        require(r["passa_economia_cenario"] == str(int(ok)), "Divergência econômica na D4")
    return {
        "cortes": 1,
        "excluidos_volume": not volume,
        "passam_volume": volume,
        "apos_volume_falha_so_taxa": volume and not taxa and parcela,
        "apos_volume_falha_so_exposicao": volume and taxa and not parcela,
        "apos_volume_falham_ambos": volume and not taxa and not parcela,
        "volume_e_risco": risco,
        "volume_e_economia_base": volume and ok_base,
        "volume_e_economia_adversa": volume and ok_adverso,
        "sobreviventes": risco and ok_base and ok_adverso,
    }


def consolidar(cortes, economias, regras):
    pares = indexar(cortes, economias)
    modelos = {}
    for c in cortes:
        resumo = modelos.setdefault(c["modelo"], {})
        for k, valor in diagnostico(c, pares[chave(c)], regras).items():
            resumo[k] = resumo.get(k, 0) + int(valor)
    totais = {k: sum(r[k] for r in modelos.values()) for k in next(iter(modelos.values()))}
    # Um sobrevivente ainda exigiria calibração e validação estatística.
    estado = "CALIBRATION_PENDING" if totais["sobreviventes"] else "NO_FEASIBLE_POLICY"
    return {"estado": estado, "modelos": modelos, "totais": totais,
            "campeao": None, "corte_selecionado": None, "producao_autorizada": False}


def parecer():
    d4.verificar(d4.PASTA / "d4_manifest.json", SHA_D4)
    arquivos = d4.executar()  # Recalcula D4 e exige identidade byte a byte.
    origem, contrato, cortes = d4.entradas()
    require({chave(c) for c in cortes} == {(m, i) for m in MODELS for i in range(89)},
            "Cobertura diferente da D3 congelada")
    linhas = list(csv.DictReader(io.StringIO(arquivos["d4_cenarios.csv"].decode("utf-8"))))
    decisao = consolidar(cortes, linhas, contrato["constraints"])
    require(decisao["estado"] in contrato["states"], "Estado desconhecido")
    return {
        "contrato": origem["contrato"], "experimento": origem["experimento"],
        "escopo": "validacao_local_v1.2_rankings_nativos", "cenarios_conciliados": len(linhas),
        "manifesto_d4_sha256": SHA_D4, "holdout_lido": False, **decisao,
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--check", action="store_true", help="Conferir o parecer versionado")
    args = cli.parse_args()
    try:
        resultado = parecer()
        if args.check:
            require(resultado == json.loads(SAIDA.read_bytes()), "Parecer divergente")
        print(json.dumps(resultado, indent=2, sort_keys=True, ensure_ascii=False))
    except (ValueError, OSError, ArithmeticError, KeyError, csv.Error) as erro:
        cli.exit(1, f"D5 interrompida: {erro}\n")
