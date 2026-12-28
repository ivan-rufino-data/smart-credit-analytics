"""Conferir a decisão da sprint e impedir aprovações por junção incorreta."""
import csv
import json
import unittest
from decimal import Decimal

from scripts import verificar_viabilidade_d5 as d5


class Viabilidade(unittest.TestCase):
    def setUp(self):
        _, contrato, self.cortes = d5.d4.entradas()
        self.regras = contrato["constraints"]
        with (d5.d4.PASTA / "d4_cenarios.csv").open(encoding="utf-8", newline="") as f:
            self.linhas = list(csv.DictReader(f))

    def consolidar(self):
        return d5.consolidar(self.cortes, self.linhas, self.regras)

    def test_parecer_reproduzivel_sem_aprovacao(self):
        r = d5.parecer()
        self.assertEqual(r, json.loads(d5.SAIDA.read_bytes()))
        self.assertEqual(r["estado"], "NO_FEASIBLE_POLICY")
        self.assertFalse(r["holdout_lido"] or r["producao_autorizada"])
        self.assertIsNone(r["campeao"])
        self.assertIsNone(r["corte_selecionado"])
        self.assertEqual(r["cenarios_conciliados"], 534)
        self.assertEqual(r["totais"]["sobreviventes"], 0)

    def test_exclusoes_mutuamente_exclusivas(self):
        resultado = self.consolidar()
        for nome, esperado in zip(d5.MODELS, [(78, 1, 0, 10), (74, 0, 0, 15), (73, 0, 1, 15)]):
            m = resultado["modelos"][nome]
            contagens = (m["excluidos_volume"], m["apos_volume_falha_so_taxa"],
                         m["apos_volume_falha_so_exposicao"], m["apos_volume_falham_ambos"])
            self.assertEqual(contagens, esperado)
            self.assertEqual(sum(contagens) + m["volume_e_risco"], m["cortes"])
        t = resultado["totais"]
        self.assertEqual((t["cortes"], t["excluidos_volume"], t["passam_volume"]), (267, 225, 42))
        self.assertEqual((t["volume_e_economia_base"], t["volume_e_economia_adversa"]), (1, 0))

    def test_ordem_das_linhas_indiferente(self):
        esperado = self.consolidar()
        self.linhas.reverse()
        self.cortes.reverse()
        self.assertEqual(self.consolidar(), esperado)

    def test_cenario_ausente_interrompe_decisao(self):
        self.linhas.pop()
        with self.assertRaisesRegex(ValueError, "ausente"):
            self.consolidar()

    def test_cenario_duplicado_interrompe_decisao(self):
        self.linhas[-1] = self.linhas[0].copy()
        with self.assertRaisesRegex(ValueError, "duplicado"):
            self.consolidar()

    def test_corte_alterado_entre_cenarios(self):
        self.linhas[1]["corte"] = "0.9"
        with self.assertRaisesRegex(ValueError, "Decisão diferente"):
            self.consolidar()

    def test_indicador_de_economia_inconsistente(self):
        self.linhas[0]["passa_economia_cenario"] = "1"
        with self.assertRaisesRegex(ValueError, "Divergência econômica"):
            self.consolidar()

    def test_limiar_de_equilibrio_adverso(self):
        elegiveis = [r for r in self.linhas if r["passa_volume"] == "1" and r["cenario"] == "adverso"]
        self.assertEqual(len(elegiveis), 42)
        for r in elegiveis:
            m, lgd = Decimal(r["margem_90d"]), Decimal(r["lgd"])
            self.assertGreater(Decimal(r["exposicao_fn"]) * (m + lgd), m * Decimal(r["valor_retido"]))
            self.assertLess(Decimal(r["contribuicao"]), 0)

    def test_sobrevivente_sintetico_encaminha_a_calibracao_sem_escolher_modelo(self):
        # 80 retidas em 100, valor de 800 em 1.000, nenhum default retido.
        c = dict(modelo="teste", indice="1", corte="0.1", elegiveis="100", retidas="80",
                 total_centavos="100000", retido_centavos="80000", defaults_retidos="0",
                 exposicao_default_centavos="0", passa_volume="1", passa_volume_e_risco="1")
        def linha(nome, resultado, ganho):
            return dict(c, cenario=nome, fn="0", valor_retido="800", exposicao_fn="0",
                        contribuicao=resultado, ganho=ganho, custo_fn="0", passa_economia_cenario="1")
        linhas = [linha("base", "48", "54"), linha("adverso", "32", "71")]
        decisao = d5.consolidar([c], linhas, self.regras)
        self.assertEqual(decisao["estado"], "CALIBRATION_PENDING")
        self.assertFalse(decisao["producao_autorizada"])
        self.assertIsNone(decisao["campeao"])
