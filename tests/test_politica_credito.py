"""Casos sintéticos. Não é necessário acessar previsões ou o conjunto de teste."""
import json
import math
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path

from src.politica_credito import (
    CONTRATO, Solicitacao, atende_retencao, avaliar_corte, carregar_limites, em_centavos,
)


def carteira_88(quantidade, valor):
    """Distribui um valor exato em cada grupo, sem nenhum evento de default."""
    total = 52_015_008
    grupos = [(quantidade, valor, 0.04), (88 - quantidade, total - valor, 0.20)]
    linhas = []
    for tamanho, montante, score in grupos:
        base, resto = divmod(montante, tamanho)
        for i in range(tamanho):
            linhas.append(Solicitacao(str(len(linhas)), base + (i < resto), 0, score))
    return linhas


def carteira_risco(valores, eventos):
    return [Solicitacao(str(i), valor, int(i < eventos), 0.12)
            for i, valor in enumerate(valores)]


class Retencao(unittest.TestCase):
    def test_funcao_original_e_fronteiras(self):
        for qtd, valor, esperado in [
            (0.80, 0.40, False), (0.79, 0.95, False), (0.95, 0.79, False),
            (0.80, 0.80, True), (0.81, 0.80, True), (0.80, 0.81, True),
        ]:
            with self.subTest(qtd=qtd, valor=valor):
                self.assertIs(atende_retencao(qtd, valor), esperado)

    def test_limites_independentes_lidos_do_json(self):
        config = json.loads(CONTRATO.read_text(encoding="utf-8"))
        regras = config["constraints"]
        regras["minimum_retention_count"] = 0.83
        regras["minimum_retention_requested_amount"] = 0.72
        regras["maximum_default_rate_count"] = 0.07
        regras["maximum_default_exposure_share_of_retained_ead"] = 0.09
        with tempfile.TemporaryDirectory() as temp:
            arquivo = Path(temp) / "teste.json"
            arquivo.write_text(json.dumps(config), encoding="utf-8")
            limites = carregar_limites(arquivo)
        self.assertEqual(limites.minimos(100, 100), (83, 72))
        self.assertTrue(atende_retencao(0.83, 0.72, limites=limites))
        r = avaliar_corte(carteira_risco([100] * 25, 2), 0.15, limites=limites)
        self.assertEqual(r.falhas, ("taxa_default",))

    def test_minimos_da_validacao(self):
        total = em_centavos("520150.08")
        self.assertEqual(carregar_limites().minimos(88, total), (71, 41_612_007))

    def test_um_centavo_abaixo(self):
        r = avaliar_corte(carteira_88(71, 41_612_006), 0.10)
        self.assertEqual(r.falhas, ("retencao_valor",))

    def test_uma_solicitacao_abaixo(self):
        r = avaliar_corte(carteira_88(70, 41_612_007), 0.10)
        self.assertEqual(r.falhas, ("retencao_quantidade",))

    def test_exatamente_nos_dois_pisos(self):
        r = avaliar_corte(carteira_88(71, 41_612_007), 0.10)
        self.assertTrue(r.atende_d2)
        self.assertEqual((r.retidas, r.retido_centavos), (71, 41_612_007))

    def test_denominadores_invalidos(self):
        for qtd, valor in [(0, 10), (10, 0), (None, 10), (10, None)]:
            with self.subTest(qtd=qtd, valor=valor), self.assertRaises(ValueError):
                carregar_limites().minimos(qtd, valor)

    def test_valor_invalido(self):
        for v in ["0", "-1", "1.001", "NaN", "Infinity", "abc", None, 4.1]:
            with self.subTest(valor=v), self.assertRaises(ValueError):
                em_centavos(v)

    def test_proporcoes_invalidas(self):
        for taxa in [-1, 1.01, None, True, float("nan")]:
            with self.subTest(taxa=taxa), self.assertRaises(ValueError):
                atende_retencao(taxa, 1)


class Risco(unittest.TestCase):
    def test_tetos_inclusivos_e_corte_individual_distinto(self):
        r = avaliar_corte(carteira_risco([100] * 25, 2), 0.15)
        self.assertEqual((r.taxa_default, r.parcela_em_default), (Fraction(2, 25),) * 2)
        self.assertTrue(r.atende_d2)

    def test_apenas_quantidade_excede_teto(self):
        r = avaliar_corte(carteira_risco([1] * 3 + [100] * 22, 3), 0.15)
        self.assertEqual(r.falhas, ("taxa_default",))

    def test_apenas_exposicao_excede_teto_por_um_centavo(self):
        r = avaliar_corte(carteira_risco([801] + [400] * 22 + [399], 1), 0.15)
        self.assertEqual(r.parcela_em_default, Fraction(801, 10000))
        self.assertEqual(r.falhas, ("exposicao_default",))

    def test_comparacao_antes_de_arredondar(self):
        r = avaliar_corte(carteira_risco([8001] + [4000] * 22 + [3999], 1), 0.15)
        self.assertEqual(r.parcela_em_default, Fraction(8001, 100000))
        self.assertEqual(r.falhas, ("exposicao_default",))

    def test_denominador_de_risco_somente_retidas(self):
        dados = carteira_risco([100] * 20, 2)
        dados += [Solicitacao(f"fora{i}", 100, 0, 0.25) for i in range(5)]
        r = avaliar_corte(dados, 0.15)
        self.assertEqual((r.taxa_default, r.parcela_em_default), (Fraction(1, 10),) * 2)
        self.assertEqual(r.falhas, ("taxa_default", "exposicao_default"))


class Integridade(unittest.TestCase):
    def test_ausencia_bloqueia_mesmo_com_retencao_suficiente(self):
        for score in [None, math.nan]:
            dados = carteira_risco([100] * 4, 0) + [Solicitacao("x", 100, 1, score)]
            r = avaliar_corte(dados, 0.15)
            self.assertEqual((r.elegiveis, r.total_centavos, r.sem_score), (5, 500, 1))
            self.assertEqual((r.retidas, r.retido_centavos, r.defaults_retidos), (4, 400, 0))
            self.assertEqual(r.falhas, ("score_ausente",))
            self.assertFalse(r.atende_d2)

    def test_empates_sao_recusados_em_bloco(self):
        dados = carteira_risco([100] * 8, 0)
        dados += [Solicitacao("a", 100, 1, 0.15), Solicitacao("b", 100, 0, 0.15)]
        r = avaliar_corte(dados, 0.15)
        self.assertEqual((r.retidas, r.defaults_retidos), (8, 0))
        self.assertTrue(r.atende_d2)

    def test_sem_retidas_nao_e_risco_zero(self):
        r = avaliar_corte(carteira_risco([100], 0), 0)
        self.assertIsNone(r.taxa_default)
        self.assertIsNone(r.parcela_em_default)
        self.assertIn("sem_retidas", r.falhas)
        self.assertFalse(r.atende_d2)

    def test_extremo_manter_todas(self):
        r = avaliar_corte([Solicitacao("x", 100, 0, 1.0)], math.nextafter(1.0, math.inf))
        self.assertEqual(r.retidas, 1)

    def test_carteira_vazia(self):
        with self.assertRaises(ValueError):
            avaliar_corte([], 0.15)

    def test_duplicidade(self):
        with self.assertRaisesRegex(ValueError, "duplicado"):
            avaliar_corte(carteira_risco([100], 0) * 2, 0.15)

    def test_dados_invalidos(self):
        for valor, evento, score in [(0, 0, 0.1), (None, 0, 0.1), (100, 2, 0.1),
                                      (100, 0, -0.1), (100, 0, 1.1), (100, 0, math.inf)]:
            with self.subTest(score=score, evento=evento, valor=valor), self.assertRaises(ValueError):
                avaliar_corte([Solicitacao("x", valor, evento, score)], 0.15)

    def test_corte_invalido(self):
        for corte in [math.nan, math.inf, -0.01, 1.01, None]:
            with self.subTest(corte=corte), self.assertRaises(ValueError):
                avaliar_corte(carteira_risco([100], 0), corte)
