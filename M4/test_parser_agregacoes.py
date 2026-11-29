import unittest

from parser import ErroSintatico, analisa
from tokenizer import tokenizer


class TestTokenizerAgregacoesEOrdenacao(unittest.TestCase):
    def test_novas_palavras_chave(self):
        tokens = tokenizer.tokeniza(
            "select count(*), sum(valor) from vendas group by categoria order by sum(valor) desc, categoria asc"
        )
        palavras = [v for t, v in tokens if t == "PALAVRA"]
        self.assertEqual(
            palavras,
            ["SELECT", "COUNT", "SUM", "FROM", "GROUP", "BY", "ORDER", "BY", "SUM", "DESC", "ASC"],
        )


class TestParserAgregacoesEOrdenacao(unittest.TestCase):
    def test_order_by_direcao_padrao_e_explicita(self):
        arvore = analisa("SELECT a, b FROM t ORDER BY a, b DESC, c ASC")
        self.assertEqual(
            arvore["order_by"],
            [
                {"alvo": {"tipo": "coluna", "nome": "a"}, "direcao": "ASC"},
                {"alvo": {"tipo": "coluna", "nome": "b"}, "direcao": "DESC"},
                {"alvo": {"tipo": "coluna", "nome": "c"}, "direcao": "ASC"},
            ],
        )

    def test_count_e_sum(self):
        arvore = analisa("SELECT COUNT(*), COUNT(id), SUM(valor) FROM vendas")
        self.assertEqual(
            arvore["colunas"],
            [
                {"tipo": "agregacao", "funcao": "COUNT", "alvo": "*"},
                {"tipo": "agregacao", "funcao": "COUNT", "alvo": "id"},
                {"tipo": "agregacao", "funcao": "SUM", "alvo": "valor"},
            ],
        )

    def test_group_by_com_order_by_em_agregacao(self):
        arvore = analisa(
            "SELECT cat, sub, COUNT(*), SUM(v) FROM t WHERE x = 1 GROUP BY cat, sub ORDER BY SUM(v) DESC"
        )
        self.assertEqual(arvore["where"], ("x", 1))
        self.assertEqual(arvore["group_by"], ["cat", "sub"])
        self.assertEqual(
            arvore["order_by"],
            [
                {
                    "alvo": {"tipo": "agregacao", "funcao": "SUM", "alvo": "v"},
                    "direcao": "DESC",
                }
            ],
        )

    def test_sum_com_asterisco_lanca_erro_sintatico(self):
        with self.assertRaises(ErroSintatico):
            analisa("SELECT SUM(*) FROM vendas")

    def test_order_sem_by_lanca_erro_sintatico(self):
        with self.assertRaises(ErroSintatico):
            analisa("SELECT a FROM t ORDER a")

    def test_group_sem_by_lanca_erro_sintatico(self):
        with self.assertRaises(ErroSintatico):
            analisa("SELECT a, COUNT(*) FROM t GROUP a")

    def test_count_sem_fecha_parenteses_lanca_erro_sintatico(self):
        with self.assertRaises(ErroSintatico):
            analisa("SELECT COUNT(* FROM t")


if __name__ == "__main__":
    unittest.main(verbosity=2)
