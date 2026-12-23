"""D4. Reproduzir os dois cenários para os mesmos cortes da D3, sem ler dados individuais."""
import argparse
import csv
import hashlib
import io
import json
import sys
from decimal import Decimal
from pathlib import Path

if __name__ == "__main__" and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.audit_sca_d1 import CONFIG, MODELS, ROOT, digest, require
from src.economia_credito import Carteira, avaliar, cenarios

PASTA = ROOT / "docs/sprint-01"
D3 = "99f4cbd93f5e758b03b2898e5732df9990ecbaff"
SHA_MANIFESTO_D3 = "0cefe34cd13755b18a36bee3d3cd23d8ea6465d499f3cc904cc2e1b9e288ab4f"
CODIGO = ("scripts/avaliar_economia_d4.py", "src/economia_credito.py", "scripts/audit_sca_d1.py")


def verificar(arquivo, esperado):
    dados = arquivo.read_bytes()
    require(hashlib.sha256(dados).hexdigest() == esperado, f"SHA-256 divergente em {arquivo.name}")
    return dados


def entradas():
    manifesto = json.loads(verificar(PASTA / "d3_manifest.json", SHA_MANIFESTO_D3))
    contrato = json.loads(verificar(CONFIG / "policy_contract.json", manifesto["contrato_sha256"]),
                          parse_float=Decimal)
    matriz = verificar(PASTA / "d3_cortes.csv", manifesto["saidas_sha256"]["d3_cortes.csv"])
    linhas = list(csv.DictReader(io.StringIO(matriz.decode("utf-8"))))
    require(len(linhas) == manifesto["pares"], "Quantidade de cortes divergente")
    return manifesto, contrato, linhas


def carteira(linha):
    return Carteira(int(linha["retidas"]), int(linha["defaults_retidos"]),
                    Decimal(linha["retido_centavos"]) / 100,
                    Decimal(linha["exposicao_default_centavos"]) / 100)


def referencia(linhas):
    """Manter todos deve descrever a mesma carteira nos três modelos."""
    integrais = [l for l in linhas if l["retidas"] == l["elegiveis"]]
    require(len(integrais) == len(MODELS) and {l["modelo"] for l in integrais} == set(MODELS),
            "Referência ausente ou duplicada")
    originais = {carteira(l) for l in integrais}
    require(len(originais) == 1, "Carteiras integrais diferentes")
    original = originais.pop()
    require(all(int(l["elegiveis"]) == original.quantidade
                and int(l["total_centavos"]) == original.valor * 100 for l in linhas),
            "Denominador original inconsistente")
    return original


def calcular(linhas, opcoes):
    original = referencia(linhas)
    for linha in linhas:
        fixos = {k: linha[k] for k in ("modelo", "indice", "corte", "passa_volume",
                                      "passa_volume_e_risco")}
        retidas = carteira(linha)
        for cenario in opcoes:
            yield {**fixos, **avaliar(original, retidas, cenario)}


def resumir(resultados, opcoes):
    for modelo in MODELS:
        for cenario in opcoes:
            grupo = [r for r in resultados if r["modelo"] == modelo and r["cenario"] == cenario.nome]
            volume = [r for r in grupo if r["passa_volume"] == "1"]
            yield {
                "modelo": modelo, "cenario": cenario.nome, "cortes": len(grupo),
                "passam_economia_cenario": sum(r["passa_economia_cenario"] for r in grupo),
                "passam_volume": len(volume),
                "volume_e_contribuicao": sum(r["passa_contribuicao"] for r in volume),
                "volume_e_ganho": sum(r["passa_ganho"] for r in volume),
                "volume_e_perda": (sum(r["passa_perda"] for r in volume)
                                   if cenario.teto_perda is not None else None),
                "volume_e_economia_cenario": sum(r["passa_economia_cenario"] for r in volume),
                "volume_risco_e_economia_cenario": sum(
                    r["passa_economia_cenario"] for r in volume if r["passa_volume_e_risco"] == "1"),
            }


def csv_bytes(linhas):
    destino = io.StringIO(newline="")
    gravador = csv.DictWriter(destino, fieldnames=list(linhas[0]), lineterminator="\n")
    gravador.writeheader()
    for linha in linhas:
        saida = linha.copy()
        for k in ("ganho_sobre_total", "perda_sobre_retido"):
            if saida.get(k) is not None:
                saida[k] = format(saida[k], ".10f")
        gravador.writerow(saida)
    return destino.getvalue().encode("utf-8")


def gerar():
    origem, contrato, linhas = entradas()
    opcoes = cenarios(contrato)
    resultados = list(calcular(linhas, opcoes))
    resumo = list(resumir(resultados, opcoes))
    arquivos = {"d4_cenarios.csv": csv_bytes(resultados), "d4_resumo.csv": csv_bytes(resumo)}
    manifesto = {
        "versao": "SCA-S01-D4-v1", "contrato": origem["contrato"],
        "contrato_sha256": origem["contrato_sha256"],
        "commit_d3": D3, "manifesto_d3_sha256": SHA_MANIFESTO_D3,
        "cortes_sha256": origem["saidas_sha256"]["d3_cortes.csv"],
        "codigo_sha256": {nome: digest(ROOT / nome) for nome in CODIGO},
        "saidas_sha256": {nome: hashlib.sha256(b).hexdigest() for nome, b in arquivos.items()},
        "metodo": "rotulos_sinteticos_90d", "exposicao": contrato["economics"]["ead_proxy"],
        "resultados_esperados": "PENDENTES_PD_CALIBRADA", "holdout_lido": False,
        "cortes": len(linhas), "cenarios": [c.nome for c in opcoes],
        "calculos_conciliados": len(resultados),
        "referencias_com_ganho_zero": sum(r["retidas"] == int(linhas[0]["elegiveis"])
                                          and r["ganho"] == 0 for r in resultados),
    }
    arquivos["d4_manifest.json"] = (json.dumps(
        manifesto, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")
    return arquivos


def executar(saida=None):
    arquivos = gerar()
    if saida is None:
        for nome, dados in arquivos.items():
            require((PASTA / nome).read_bytes() == dados, f"Divergência em {nome}")
    else:
        saida.mkdir(parents=True, exist_ok=True)
        require(not any((saida / nome).exists() for nome in arquivos),
                "Saída existente. Use uma nova pasta")
        for nome, dados in arquivos.items():
            with (saida / nome).open("xb") as f:
                f.write(dados)
    return arquivos


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--output", type=Path, help="Gravar cópia nova em vez de verificar os arquivos")
    cli.add_argument("--example", action="store_true", help="Mostrar a conta da regressão, índice 80")
    args = cli.parse_args()
    try:
        arquivos = executar(args.output)
        if args.example:
            for r in csv.DictReader(io.StringIO(arquivos["d4_cenarios.csv"].decode("utf-8"))):
                if r["modelo"] == "LogisticRegression" and r["indice"] == "80":
                    print(f"{r['cenario']} | ganho = contribuição - referência = "
                          f"{r['contribuicao']} - ({r['contribuicao_integral']}) = {r['ganho']}")
                    print(f"  perdas evitadas - margem recusada = "
                          f"{r['perda_evitada']} - {r['custo_fp']} = {r['ganho']}")
        else:
            print(arquivos["d4_resumo.csv"].decode("utf-8"), end="")
    except (ValueError, OSError, ArithmeticError, KeyError, csv.Error) as exc:
        cli.exit(1, f"D4 falhou: {exc}\n")
