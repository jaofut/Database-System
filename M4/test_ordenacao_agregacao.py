"""Testes de ponta a ponta do tópico 6: ORDER BY (com ordenação externa), COUNT, SUM e GROUP BY.

Os testes rodam o SQL no MiniDB (executor) e conferem o resultado. Para forçar a ordenação
externa usamos limite_ordenacao_bytes pequeno, que obriga o OrdenadorExterno a gravar runs em disco.
"""
import os
import random
import tempfile
import unittest

from executor import MiniDB
from catalogo import ErroSemantico
from ordenacao_externa import OrdenadorExterno
from parser import ErroSintatico

NOTAS = [("Ana", "BD", 8), ("Bia", "SO", 6), ("Caio", "BD", 10), ("Duda", "SO", 4),
         ("Edu", "ED", 7), ("Fabi", "BD", 5), ("Gus", "ED", 9)]


class BaseBanco(unittest.TestCase):
    LIMITE = None          # None = limite padrão (a ordenação cabe na memória)

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.caminho = os.path.join(self.dir.name, "t.db")
        self.db = MiniDB(self.caminho, limite_ordenacao_bytes=self.LIMITE)
        self.db.executa("CREATE TABLE n (aluno CHAR(10), curso CHAR(5), nota INT)")
        for aluno, curso, nota in NOTAS:
            self.db.executa(f"INSERT INTO n VALUES ('{aluno}', '{curso}', {nota})")

    def tearDown(self):
        self.db.fecha()
        self.dir.cleanup()

    def linhas(self, sql):
        return self.db.executa(sql).linhas


# ------------------------------------------------------------------ ORDER BY
class TestOrderBy(BaseBanco):
    def test_crescente_e_o_padrao(self):
        self.assertEqual([l[0] for l in self.linhas("SELECT nota FROM n ORDER BY nota")], [4, 5, 6, 7, 8, 9, 10])
        self.assertEqual(self.linhas("SELECT nota FROM n ORDER BY nota ASC"),
                         self.linhas("SELECT nota FROM n ORDER BY nota"))

    def test_descendente(self):
        self.assertEqual([l[0] for l in self.linhas("SELECT nota FROM n ORDER BY nota DESC")], [10, 9, 8, 7, 6, 5, 4])

    def test_select_asterisco_devolve_a_linha_inteira(self):
        self.assertEqual(self.linhas("SELECT * FROM n ORDER BY nota DESC")[0], ("Caio", "BD", 10))

    def test_ordena_texto(self):
        self.assertEqual([l[0] for l in self.linhas("SELECT aluno FROM n ORDER BY aluno DESC")],
                         ["Gus", "Fabi", "Edu", "Duda", "Caio", "Bia", "Ana"])

    def test_chave_composta_mistura_asc_e_desc(self):
        r = self.linhas("SELECT aluno FROM n ORDER BY curso, nota DESC")
        self.assertEqual([l[0] for l in r], ["Caio", "Ana", "Fabi", "Gus", "Edu", "Bia", "Duda"])

    def test_ordena_por_coluna_que_nao_esta_na_projecao(self):
        self.assertEqual(self.linhas("SELECT aluno FROM n ORDER BY nota DESC")[0], ("Caio",))

    def test_projecao_respeita_a_ordem_pedida(self):
        r = self.db.executa("SELECT nota, aluno FROM n ORDER BY nota")
        self.assertEqual(r.colunas, ["nota", "aluno"])
        self.assertEqual(r.linhas[0], (4, "Duda"))

    def test_com_where(self):
        self.assertEqual(self.linhas("SELECT aluno FROM n WHERE curso = 'BD' ORDER BY nota"),
                         [("Fabi",), ("Ana",), ("Caio",)])

    def test_empates_mantem_a_ordem_de_insercao(self):
        self.db.executa("INSERT INTO n VALUES ('Zeca', 'BD', 8)")
        self.assertEqual(self.linhas("SELECT aluno FROM n WHERE nota = 8 ORDER BY nota"), [("Ana",), ("Zeca",)])

    def test_tabela_vazia(self):
        self.db.executa("CREATE TABLE v (a INT)")
        self.assertEqual(self.linhas("SELECT * FROM v ORDER BY a"), [])

    def test_where_sem_resultado(self):
        self.assertEqual(self.linhas("SELECT * FROM n WHERE curso = 'XX' ORDER BY nota"), [])

    def test_texto_com_acento_e_vazio(self):
        self.db.executa("CREATE TABLE p (nome CHAR(10))")
        for nome in ["Zé", "", "Ângelo", "Ana"]:
            self.db.executa(f"INSERT INTO p VALUES ('{nome}')")
        self.assertEqual([l[0] for l in self.linhas("SELECT nome FROM p ORDER BY nome")],
                         ["", "Ana", "Zé", "Ângelo"])

    def test_int_extremos(self):
        self.db.executa("CREATE TABLE g (v INT)")
        for v in [0, 2147483647, 5, 1]:
            self.db.executa(f"INSERT INTO g VALUES ({v})")
        self.assertEqual([l[0] for l in self.linhas("SELECT v FROM g ORDER BY v DESC")], [2147483647, 5, 1, 0])

    def test_coluna_inexistente(self):
        with self.assertRaises(ErroSemantico):
            self.db.executa("SELECT * FROM n ORDER BY idade")

    def test_resultado_persiste_depois_de_reabrir(self):
        self.db.fecha()
        self.db = MiniDB(self.caminho, limite_ordenacao_bytes=self.LIMITE)
        self.assertEqual(self.linhas("SELECT nota FROM n ORDER BY nota DESC")[0], (10,))


# ------------------------------------------------------------------ COUNT e SUM
class TestCountESum(BaseBanco):
    def test_count_estrela(self):
        self.assertEqual(self.linhas("SELECT COUNT(*) FROM n"), [(7,)])

    def test_count_coluna_e_sum(self):
        r = self.db.executa("SELECT COUNT(aluno), SUM(nota) FROM n")
        self.assertEqual(r.colunas, ["COUNT(aluno)", "SUM(nota)"])
        self.assertEqual(r.linhas, [(7, 49)])

    def test_com_where(self):
        self.assertEqual(self.linhas("SELECT COUNT(*), SUM(nota) FROM n WHERE curso = 'BD'"), [(3, 23)])

    def test_sem_linhas_conta_zero_e_soma_nula(self):
        self.assertEqual(self.linhas("SELECT COUNT(*), SUM(nota) FROM n WHERE curso = 'XX'"), [(0, None)])

    def test_resultado_vazio_imprime_null(self):
        texto = str(self.db.executa("SELECT SUM(nota) FROM n WHERE curso = 'XX'"))
        self.assertIn("NULL", texto)
        self.assertTrue(texto.endswith("(1 linha)"))

    def test_tabela_vazia(self):
        self.db.executa("CREATE TABLE v (a INT)")
        self.assertEqual(self.linhas("SELECT COUNT(*), SUM(a) FROM v"), [(0, None)])

    def test_soma_passa_de_32_bits(self):
        self.db.executa("CREATE TABLE g (v INT)")
        for _ in range(3):
            self.db.executa("INSERT INTO g VALUES (2147483647)")
        self.assertEqual(self.linhas("SELECT SUM(v) FROM g"), [(3 * 2147483647,)])

    def test_sum_em_coluna_char_e_erro(self):
        with self.assertRaises(ErroSemantico):
            self.db.executa("SELECT SUM(aluno) FROM n")

    def test_sum_com_asterisco_e_erro_sintatico(self):
        with self.assertRaises(ErroSintatico):
            self.db.executa("SELECT SUM(*) FROM n")

    def test_coluna_inexistente(self):
        with self.assertRaises(ErroSemantico):
            self.db.executa("SELECT COUNT(idade) FROM n")

    def test_misturar_coluna_e_agregacao_sem_group_by_e_erro(self):
        with self.assertRaises(ErroSemantico):
            self.db.executa("SELECT aluno, COUNT(*) FROM n")

    def test_asterisco_com_agregacao_e_erro(self):
        with self.assertRaises(ErroSemantico):
            self.db.executa("SELECT * FROM n GROUP BY curso")


# ------------------------------------------------------------------ GROUP BY
class TestGroupBy(BaseBanco):
    def test_count_e_sum_por_grupo(self):
        r = self.db.executa("SELECT curso, COUNT(*), SUM(nota) FROM n GROUP BY curso")
        self.assertEqual(r.colunas, ["curso", "COUNT(*)", "SUM(nota)"])
        self.assertEqual(sorted(r.linhas), [("BD", 3, 23), ("ED", 2, 16), ("SO", 2, 10)])

    def test_ordem_das_colunas_segue_o_select(self):
        r = self.db.executa("SELECT SUM(nota), curso FROM n GROUP BY curso ORDER BY curso")
        self.assertEqual(r.colunas, ["SUM(nota)", "curso"])
        self.assertEqual(r.linhas[0], (23, "BD"))

    def test_order_by_na_coluna_do_grupo(self):
        self.assertEqual(self.linhas("SELECT curso, COUNT(*) FROM n GROUP BY curso ORDER BY curso DESC"),
                         [("SO", 2), ("ED", 2), ("BD", 3)])

    def test_order_by_em_agregacao(self):
        self.assertEqual(self.linhas("SELECT curso, SUM(nota) FROM n GROUP BY curso ORDER BY SUM(nota) DESC"),
                         [("BD", 23), ("ED", 16), ("SO", 10)])

    def test_order_by_agregacao_com_desempate_pelo_grupo(self):
        self.assertEqual(self.linhas("SELECT curso, COUNT(*) FROM n GROUP BY curso ORDER BY COUNT(*) DESC, curso DESC"),
                         [("BD", 3), ("SO", 2), ("ED", 2)])

    def test_order_by_agregacao_que_nao_esta_no_select(self):
        self.assertEqual(self.linhas("SELECT curso FROM n GROUP BY curso ORDER BY SUM(nota)"),
                         [("SO",), ("ED",), ("BD",)])

    def test_group_by_sem_agregacao_equivale_a_distinct(self):
        self.assertEqual(sorted(self.linhas("SELECT curso FROM n GROUP BY curso")), [("BD",), ("ED",), ("SO",)])

    def test_dois_grupos(self):
        self.db.executa("CREATE TABLE p (a CHAR(3), b INT, v INT)")
        for a, b, v in [("x", 1, 1), ("x", 2, 2), ("x", 1, 3), ("y", 1, 4)]:
            self.db.executa(f"INSERT INTO p VALUES ('{a}', {b}, {v})")
        r = self.linhas("SELECT a, b, SUM(v) FROM p GROUP BY a, b ORDER BY a, b")
        self.assertEqual(r, [("x", 1, 4), ("x", 2, 2), ("y", 1, 4)])

    def test_com_where(self):
        r = self.linhas("SELECT curso, COUNT(*) FROM n WHERE nota = 8 GROUP BY curso")
        self.assertEqual(r, [("BD", 1)])

    def test_where_sem_linhas_nao_devolve_grupos(self):
        self.assertEqual(self.linhas("SELECT curso, COUNT(*) FROM n WHERE curso = 'XX' GROUP BY curso"), [])

    def test_tabela_vazia_com_group_by(self):
        self.db.executa("CREATE TABLE v (a INT)")
        self.assertEqual(self.linhas("SELECT a, COUNT(*) FROM v GROUP BY a"), [])

    def test_coluna_fora_do_group_by_e_erro(self):
        with self.assertRaises(ErroSemantico):
            self.db.executa("SELECT aluno, COUNT(*) FROM n GROUP BY curso")

    def test_order_by_coluna_fora_do_group_by_e_erro(self):
        with self.assertRaises(ErroSemantico):
            self.db.executa("SELECT curso FROM n GROUP BY curso ORDER BY nota")

    def test_agregacao_em_order_by_sem_group_by_e_erro(self):
        with self.assertRaises(ErroSemantico):
            self.db.executa("SELECT aluno FROM n ORDER BY COUNT(*)")

    def test_coluna_do_group_by_inexistente(self):
        with self.assertRaises(ErroSemantico):
            self.db.executa("SELECT curso FROM n GROUP BY idade")


# ------------------------------------------------------------------ ordenação externa pelo executor
class TestOrdenacaoExternaNoExecutor(BaseBanco):
    """Com um limite de memória minúsculo as mesmas consultas precisam dar o mesmo resultado."""
    LIMITE = 64

    def test_order_by_com_limite_pequeno(self):
        self.assertEqual([l[0] for l in self.linhas("SELECT nota FROM n ORDER BY nota DESC")], [10, 9, 8, 7, 6, 5, 4])

    def test_group_by_e_order_by_com_limite_pequeno(self):
        self.assertEqual(self.linhas("SELECT curso, SUM(nota) FROM n GROUP BY curso ORDER BY SUM(nota) DESC"),
                         [("BD", 23), ("ED", 16), ("SO", 10)])

    def test_tabela_grande_em_varias_paginas(self):
        random.seed(7)
        self.db.executa("CREATE TABLE g (k INT, v INT)")
        dados = [(random.randint(0, 30), i) for i in range(600)]       # várias páginas de dados
        for k, v in dados:
            self.db.executa(f"INSERT INTO g VALUES ({k}, {v})")

        r = self.linhas("SELECT v FROM g ORDER BY k DESC, v")
        esperado = [v for _, v in sorted(dados, key=lambda t: (-t[0], t[1]))]
        self.assertEqual([l[0] for l in r], esperado)

        r = self.linhas("SELECT k, COUNT(*), SUM(v) FROM g GROUP BY k ORDER BY k")
        self.assertEqual(len(r), len({k for k, _ in dados}))
        self.assertEqual(sum(l[1] for l in r), len(dados))
        self.assertEqual(sum(l[2] for l in r), sum(v for _, v in dados))
        self.assertEqual([l[0] for l in r], sorted({k for k, _ in dados}))


class TestOrdenadorExterno(unittest.TestCase):
    """Teste direto da classe OrdenadorExterno: runs, passadas de intercalação e limpeza do disco."""

    def ordena(self, linhas, criterios, **kw):
        o = OrdenadorExterno(criterios, **kw)
        return o, list(o.ordena(iter(linhas)))

    def test_cabe_no_buffer_nao_cria_runs(self):
        o, saida = self.ordena([(3,), (1,), (2,)], [(0, "ASC")], limite_bytes=10_000)
        self.assertEqual(saida, [(1,), (2,), (3,)])
        self.assertEqual(o.runs_criados, 0)
        self.assertIsNone(o.ultimo_diretorio_temp)

    def test_nao_cabe_cria_varias_runs_em_disco(self):
        o, saida = self.ordena([(i,) for i in range(100, 0, -1)], [(0, "ASC")], limite_bytes=60, max_merge_ways=100)
        self.assertEqual(saida, [(i,) for i in range(1, 101)])
        self.assertGreater(o.runs_criados, 1)
        self.assertEqual(o.passes_merge, 1)            # uma só fusão, sem passadas intermediárias

    def test_varias_passadas_de_intercalacao(self):
        o, saida = self.ordena([(i,) for i in range(100, 0, -1)], [(0, "ASC")], limite_bytes=60, max_merge_ways=2)
        self.assertEqual(saida, [(i,) for i in range(1, 101)])
        self.assertGreater(o.passes_merge, 2)

    def test_descendente_com_texto_e_chave_composta(self):
        random.seed(3)
        dados = [(random.choice(["a", "b", "ç"]), random.randint(0, 9), i) for i in range(300)]
        _, saida = self.ordena(dados, [(0, "DESC"), (1, "ASC")], limite_bytes=120, max_merge_ways=3)
        esperado = sorted(sorted(dados, key=lambda r: r[1]), key=lambda r: r[0], reverse=True)
        self.assertEqual(saida, esperado)

    def test_estabilidade(self):
        dados = [(i % 3, i) for i in range(90)]
        _, saida = self.ordena(dados, [(0, "ASC")], limite_bytes=80, max_merge_ways=2)
        self.assertEqual(saida, sorted(dados, key=lambda r: r[0]))

    def test_entrada_vazia(self):
        _, saida = self.ordena([], [(0, "ASC")], limite_bytes=60)
        self.assertEqual(saida, [])

    def test_valores_nulos_nao_quebram(self):
        _, saida = self.ordena([(None,), (2,), (1,)], [(0, "ASC")], limite_bytes=10_000)
        self.assertEqual(saida, [(1,), (2,), (None,)])

    def test_apaga_os_arquivos_temporarios(self):
        o, _ = self.ordena([(i,) for i in range(200, 0, -1)], [(0, "ASC")], limite_bytes=60, max_merge_ways=2)
        self.assertIsNotNone(o.ultimo_diretorio_temp)
        self.assertFalse(os.path.exists(o.ultimo_diretorio_temp))

    @unittest.skipIf(os.name == "nt", "no Windows os arquivos das runs ainda estao abertos quando o gerador e fechado")
    def test_apaga_os_arquivos_se_o_consumidor_desiste(self):
        o = OrdenadorExterno([(0, "ASC")], limite_bytes=60, max_merge_ways=100)
        gerador = o.ordena(iter([(i,) for i in range(200, 0, -1)]))
        next(gerador)
        self.assertTrue(os.path.exists(o.ultimo_diretorio_temp))
        gerador.close()
        self.assertFalse(os.path.exists(o.ultimo_diretorio_temp))

    def test_limite_invalido(self):
        with self.assertRaises(ValueError):
            OrdenadorExterno([(0, "ASC")], limite_bytes=0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
