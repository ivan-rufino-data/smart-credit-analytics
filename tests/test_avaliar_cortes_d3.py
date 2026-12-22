"""Controles públicos da D3 com casos sintéticos e a matriz agregada."""
import csv
import hashlib
import json
import math
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from scripts import avaliar_cortes_d3 as d3
from src.politica_credito import Solicitacao, carregar_limites


def exemplo(scores):
    return [Solicitacao(str(i), 100, 0, score) for i, score in enumerate(scores)]


def ler(nome):
    with (d3.DESTINO / nome).open(encoding="utf-8", newline="") as arquivo:
        return list(csv.DictReader(arquivo))


class Varredura(unittest.TestCase):
    def test_extremos_empates_e_corte_estrito(self):
        dados = exemplo([0.5, 0.0, 1.0, 0.5])
        linhas = list(d3.varrer("teste", dados, carregar_limites()))
        self.assertEqual([l["retidas"] for l in linhas], [0, 1, 3, 4])
        self.assertEqual([float(l["corte"]) for l in linhas],
                         [0.0] + [math.nextafter(x, math.inf) for x in (0.0, 0.5, 1.0)])
        self.assertEqual(linhas[0]["taxa_default"], "")
        self.assertIn("sem_retidas", linhas[0]["falhas"])
        self.assertEqual(linhas[-1]["passa_volume_e_risco"], 1)

    def test_cortes_independentes_da_ordem_e_dos_rotulos(self):
        dados = exemplo([0.5, 0.75, 0.25, 0.25])
        alterados = [Solicitacao(x.application_id, 300, 1, x.score) for x in reversed(dados)]
        self.assertEqual(list(d3.cortes(dados)), list(d3.cortes(alterados)))

    def test_scores_incompletos_interrompem_a_varredura(self):
        for scores in ([], [0.1, None], [math.nan], [math.inf], [-0.01], [1.01]):
            with self.subTest(scores=scores), self.assertRaises(ValueError):
                list(d3.cortes(exemplo(scores)))

    def test_origem_local_hash_e_precisao_xgboost(self):
        dados = ("application_id,requested_amount,target_default_90d_modeling,"
                 "LogisticRegression,RandomForest,XGBoost\n"
                 "a,100.01,0,0.1,0.15,0.16737562\n").encode()
        pins = {"results": {d3.ARQUIVO: hashlib.sha256(dados).hexdigest()}}
        with TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            arq = raiz / "comparison_v1_2" / "results" / d3.ARQUIVO
            arq.parent.mkdir(parents=True)
            arq.write_bytes(dados)
            carteiras = d3.ler_validacao(raiz, pins)
            self.assertEqual(carteiras["XGBoost"][0].score, 0.1673756241798401)
            self.assertEqual(carteiras["RandomForest"][0].valor_centavos, 10001)
            arq.write_bytes(dados.replace(b"100.01", b"100.02"))
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                d3.ler_validacao(raiz, pins)

    def test_preserva_origem_e_saidas_anteriores(self):
        with TemporaryDirectory() as pasta, patch.object(
                d3, "gerar", return_value={"d3_exclusoes.csv": b"teste\n"}):
            raiz = Path(pasta) / "origem"
            destino = Path(pasta) / "saida"
            with self.assertRaises(ValueError):
                d3.executar(raiz, raiz / "results")
            d3.executar(raiz, destino)
            with self.assertRaises(ValueError):
                d3.executar(raiz, destino)
            self.assertEqual((destino / "d3_exclusoes.csv").read_bytes(), b"teste\n")


class Evidencias(unittest.TestCase):
    def test_manifesto_e_proveniencia(self):
        m = json.loads((d3.DESTINO / "d3_manifest.json").read_text(encoding="utf-8"))
        pins = d3.read_json(d3.PINS)
        self.assertEqual(m["entrada_sha256"], pins["results"][d3.ARQUIVO])
        self.assertEqual(m["contrato_sha256"], pins["config"]["policy_contract.json"])
        self.assertEqual(set(m["codigo_sha256"]), set(d3.CODIGO))
        self.assertEqual(set(m["saidas_sha256"]), {"d3_cortes.csv", "d3_exclusoes.csv"})
        for nome, sha in m["codigo_sha256"].items():
            self.assertEqual(d3.digest(d3.ROOT / nome), sha)
        for nome, sha in m["saidas_sha256"].items():
            self.assertEqual(d3.digest(d3.DESTINO / nome), sha)
        self.assertEqual((m["pares"], m["passam_volume"], m["passam_volume_e_risco"]), (267, 42, 0))

    def test_quatro_regras_por_produto_cruzado(self):
        # Referência independente para os limites fixos de 4/5 e 2/25 do contrato 1.0.
        for linha in ler("d3_cortes.csv"):
            n, v, d, e = (int(linha[k]) for k in (
                "retidas", "retido_centavos", "defaults_retidos", "exposicao_default_centavos"))
            esperado = set()
            if 5 * n < 4 * 88:
                esperado.add("retencao_quantidade")
            if 5 * v < 4 * 52_015_008:
                esperado.add("retencao_valor")
            self.assertEqual(int(linha["passa_volume"]), int(not esperado))
            if n == 0:
                esperado.add("sem_retidas")
            if 25 * d > 2 * n:
                esperado.add("taxa_default")
            if 25 * e > 2 * v:
                esperado.add("exposicao_default")
            self.assertEqual(set(linha["falhas"].split("|")), esperado or {"OK"})
            self.assertEqual(int(linha["passa_volume_e_risco"]), int(not esperado))

    def test_referencia_da_issue_e_exclusoes_sem_dupla_contagem(self):
        matriz = ler("d3_cortes.csv")
        resumo = ler("d3_exclusoes.csv")
        self.assertEqual(len(matriz), 267)
        self.assertEqual([l["modelo"] for l in resumo], list(d3.MODELS))
        for modelo, volume, tabela in zip(d3.MODELS, (11, 15, 16), resumo):
            linhas = [l for l in matriz if l["modelo"] == modelo]
            self.assertEqual([int(l["indice"]) for l in linhas], list(range(89)))
            self.assertEqual([int(l["retidas"]) for l in linhas], list(range(89)))
            cortes = [float(l["corte"]) for l in linhas]
            self.assertEqual(cortes, sorted(set(cortes)))
            self.assertEqual(sum(int(l["passa_volume"]) for l in linhas), volume)
            self.assertEqual(sum(int(l["passa_volume_e_risco"]) for l in linhas), 0)
            for linha in linhas:
                for coluna in ("passa_volume", "passa_volume_e_risco"):
                    linha[coluna] = int(linha[coluna])
            self.assertEqual({k: str(v) for k, v in d3.resumir(linhas).items()}, tabela)
            self.assertEqual(sum(int(v) for k, v in tabela.items() if k.startswith("apos_volume_")),
                             volume)
