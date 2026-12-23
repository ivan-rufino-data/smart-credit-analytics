"""Testes públicos com carteiras sintéticas e os 267 agregados da D3."""
import csv
import json
import unittest
from decimal import Decimal as D
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts import avaliar_economia_d4 as d4
from src.economia_credito import Carteira, avaliar, cenarios


class Economia(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _, contrato, _ = d4.entradas()
        cls.base, cls.adverso = cenarios(contrato)

    def test_valores_do_contrato(self):
        self.assertEqual((self.base.margem, self.base.lgd, self.base.ganho_minimo,
                          self.base.teto_perda), (D(".06"), D(".60"), D(".01"), D(".048")))
        self.assertEqual((self.adverso.margem, self.adverso.lgd), (D(".04"), D(".75")))
        self.assertIsNone(self.adverso.teto_perda)

    def test_fn_fp_sem_dupla_contagem(self):
        total = Carteira(4, 2, D(1000), D(100))
        retidas = Carteira(2, 1, D(840), D(40))
        r = avaliar(total, retidas, self.base)
        self.assertEqual((r["fn"], r["fp"]), (1, 1))
        self.assertEqual((r["custo_fn"], r["custo_fp"]), (24, 6))
        self.assertEqual((r["contribuicao"], r["contribuicao_integral"]), (24, -6))
        self.assertEqual((r["perda_evitada"], r["ganho"]), (36, 30))

    def test_ganho_minimo_com_denominador_original_e_sem_arredondar(self):
        for evitada, esperado in [("100.00", 1), ("99.99", 0)]:
            total = Carteira(2, 1, D(6000), D(evitada))
            retidas = Carteira(1, 0, total.adimplente, D(0))
            r = avaliar(total, retidas, self.base)
            self.assertEqual(r["passa_ganho"], esperado)
            self.assertEqual(r["ganho_sobre_total"], r["ganho"] / 6000)

    def test_perda_no_teto_e_um_centavo_a_mais_de_exposicao(self):
        total = Carteira(4, 2, D(1200), D(200))
        for exposicao, esperado in [("80.00", 1), ("80.01", 0)]:
            r = avaliar(total, Carteira(2, 1, D(1000), D(exposicao)), self.base)
            self.assertEqual(r["passa_perda"], esperado)
            self.assertEqual(r["perda_sobre_retido"], r["custo_fn"] / 1000)

    def test_contribuicao_zero_e_igualdade_no_adverso(self):
        base = Carteira(2, 1, D(110), D(10))
        self.assertEqual(avaliar(base, base, self.base)["passa_contribuicao"], 0)
        adversa = Carteira(2, 1, D(7900), D(400))
        r = avaliar(adversa, adversa, self.adverso)
        self.assertEqual((r["ganho"], r["contribuicao"], r["passa_economia_cenario"]), (0, 0, 1))
        self.assertIsNone(r["passa_perda"])

    def test_recusar_todos_sem_taxa_ficticia(self):
        r = avaliar(Carteira(2, 1, D(110), D(10)), Carteira(0, 0, D(0), D(0)), self.base)
        self.assertIsNone(r["perda_sobre_retido"])
        self.assertEqual((r["contribuicao"], r["passa_perda"], r["passa_economia_cenario"]), (0, 0, 0))

    def test_original_vazia_e_subconjunto_invalido(self):
        vazia = Carteira(0, 0, D(0), D(0))
        with self.assertRaises(ValueError):
            avaliar(vazia, vazia, self.base)
        with self.assertRaises(ValueError):
            avaliar(Carteira(3, 1, D(100), D(10)), Carteira(2, 1, D(90), D(15)), self.base)


class Reconciliacao(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _, _, linhas = d4.entradas()
        cls.cortes = {(r["modelo"], r["indice"]): r for r in linhas}
        with (d4.PASTA / "d4_cenarios.csv").open(encoding="utf-8", newline="") as f:
            cls.resultados = list(csv.DictReader(f))

    def test_dois_cenarios_por_corte_com_decisoes_fixas(self):
        chaves = set()
        for r in self.resultados:
            chave = r["modelo"], r["indice"]
            original = self.cortes[chave]
            chaves.add((*chave, r["cenario"]))
            for k in ("corte", "retidas", "passa_volume", "passa_volume_e_risco"):
                self.assertEqual(r[k], original[k])
            self.assertEqual(100 * D(r["valor_retido"]), int(original["retido_centavos"]))
            self.assertEqual(100 * D(r["exposicao_fn"]), int(original["exposicao_default_centavos"]))
            self.assertEqual(r["fn"], original["defaults_retidos"])
        self.assertEqual((len(self.cortes), len(self.resultados)), (267, 534))
        self.assertEqual(chaves, {(*k, c) for k in self.cortes for c in ("base", "adverso")})

    def test_reconciliacao_independente_em_inteiros(self):
        # Um centavo de exposição vezes um ponto percentual vale 0,0001 unidade.
        for r in self.resultados:
            linha = self.cortes[r["modelo"], r["indice"]]
            valor, ruim = int(linha["retido_centavos"]), int(linha["exposicao_default_centavos"])
            base = r["cenario"] == "base"
            m, lgd = (6, 60) if base else (4, 75)
            fp = (44_900_747 - (valor - ruim)) * m
            fn = ruim * lgd
            evitada = (7_114_261 - ruim) * lgd
            ganho = evitada - fp
            contribuicao = 44_900_747 * m - fp - fn
            for k, v in {"custo_fp": fp, "custo_fn": fn, "perda_evitada": evitada,
                         "ganho": ganho, "contribuicao": contribuicao}.items():
                self.assertEqual(D(r[k]) * 10000, v, (linha["modelo"], linha["indice"], k))
            self.assertEqual(D(r["ganho"]), D(r["contribuicao"]) - D(r["contribuicao_integral"]))
            ok = (contribuicao > 0 and ganho >= 52_015_008 and fn * 10 <= 48 * valor
                  if base else contribuicao >= 0 and ganho >= 0)
            self.assertEqual(int(r["passa_economia_cenario"]), int(ok))

    def test_manter_todos_tem_ganho_zero(self):
        referencia = [r for r in self.resultados if r["retidas"] == "88"]
        self.assertEqual(len(referencia), 6)
        for r in referencia:
            for k in ("ganho", "ganho_sobre_total", "custo_fp", "perda_evitada"):
                self.assertEqual(D(r[k]), 0)
            self.assertEqual(D(r["contribuicao"]), D(r["contribuicao_integral"]))

    def test_ganho_positivo_com_contribuicao_negativa(self):
        r, = [x for x in self.resultados if x["modelo"] == "LogisticRegression"
              and x["indice"] == "80" and x["cenario"] == "adverso"]
        self.assertEqual(D(r["ganho"]), D("25695.1805"))
        self.assertEqual(D(r["contribuicao"]), D("-9701.4782"))
        self.assertEqual(r["passa_economia_cenario"], "0")

    def test_arquivos_reproduziveis_e_pd_pendente(self):
        manifesto = json.loads(d4.executar()["d4_manifest.json"])
        self.assertEqual(manifesto["resultados_esperados"], "PENDENTES_PD_CALIBRADA")
        self.assertEqual(manifesto["calculos_conciliados"], 534)
        self.assertEqual(manifesto["referencias_com_ganho_zero"], 6)

    def test_rejeita_troca_de_arquivo_e_preserva_evidencias(self):
        with TemporaryDirectory() as pasta:
            destino = Path(pasta)
            d4.executar(destino)
            with self.assertRaisesRegex(ValueError, "Saída existente"):
                d4.executar(destino)
            f = destino / "d4_cenarios.csv"
            sha = d4.digest(f)
            f.write_bytes(f.read_bytes().replace(b"0.06", b"0.07", 1))
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                d4.verificar(f, sha)
