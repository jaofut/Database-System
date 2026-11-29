import os
import sys
import tempfile
import unittest

_DIRETORIO_ATUAL = os.path.dirname(os.path.abspath(__file__))
if _DIRETORIO_ATUAL not in sys.path:
    sys.path.insert(0, _DIRETORIO_ATUAL)

from rodaComando import main, PROMPT  


def _simulador_io(comandos):
    iterador = iter(comandos)
    prompts = []
    saidas = []

    def entrada(prompt=""):
        prompts.append(prompt)
        try:
            return next(iterador)
        except StopIteration:
            raise EOFError from None

    def saida(texto=""):
        saidas.append(str(texto))

    return entrada, saida, prompts, saidas


class TestRodaComandoFuncionalidadesPrincipais(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.caminho = os.path.join(self.dir.name, "teste.db")

    def tearDown(self):
        self.dir.cleanup()

    def test_fluxo_create_insert_select(self):
        comandos = [
            "CREATE TABLE aluno (id INT, nome CHAR(20));",
            "INSERT INTO aluno VALUES (1, 'Ana');",
            "SELECT * FROM aluno;",
        ]
        entrada, saida, prompts, saidas = _simulador_io(comandos)

        main([self.caminho], entrada=entrada, saida=saida)

        self.assertTrue(all(p == PROMPT for p in prompts))
        self.assertEqual(saidas[0], "OK")
        self.assertEqual(saidas[1], "OK 1")
        self.assertEqual(saidas[2], "id | nome\n---+-----\n1  | Ana\n(1 linha)")

    def test_ignora_entradas_vazias(self):
        comandos = [
            "",
            "   ",
            "CREATE TABLE t (id INT);",
            "\t",
            "INSERT INTO t VALUES (10);",
            "SELECT id FROM t;",
        ]
        entrada, saida, _, saidas = _simulador_io(comandos)

        main([self.caminho], entrada=entrada, saida=saida)

        self.assertEqual(saidas, ["OK", "OK 1", "id\n--\n10\n(1 linha)"])

    def test_recupera_de_erros_lexico_sintatico_e_semantico(self):
        comandos = [
            "SELECT * FROM aluno WHERE nome = 'sem fechar",
            "SELECIONA * FROM aluno;",
            "SELECT * FROM inexistente;",
            "CREATE TABLE ok (id INT);",
            "INSERT INTO ok VALUES (7);",
            "SELECT * FROM ok;",
        ]
        entrada, saida, _, saidas = _simulador_io(comandos)

        main([self.caminho], entrada=entrada, saida=saida)

        self.assertTrue(saidas[0].startswith("Erro: "))
        self.assertTrue(saidas[1].startswith("Erro: "))
        self.assertTrue(saidas[2].startswith("Erro: "))
        self.assertEqual(saidas[3], "OK")
        self.assertEqual(saidas[4], "OK 1")
        self.assertEqual(saidas[5], "id\n--\n7\n(1 linha)")


class TestRodaComandoAuxiliares(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.caminho = os.path.join(self.dir.name, "persistencia.db")

    def tearDown(self):
        self.dir.cleanup()

    def test_encerramento_exit_e_quit_persiste_dados(self):
        entrada1, saida1, _, saidas1 = _simulador_io([
            "CREATE TABLE curso (id INT, nome CHAR(10));",
            "INSERT INTO curso VALUES (1, 'BD');",
            "exit;",
            "SELECT * FROM curso;",  # não deve ser executado após exit
        ])
        main([self.caminho], entrada=entrada1, saida=saida1)
        self.assertEqual(saidas1, ["OK", "OK 1", "Sessão encerrada."])

        entrada2, saida2, _, saidas2 = _simulador_io([
            "SELECT * FROM curso;",
            "QUIT",
        ])
        main([self.caminho], entrada=entrada2, saida=saida2)
        self.assertEqual(saidas2, ["id | nome\n---+-----\n1  | BD\n(1 linha)", "Sessão encerrada."])

    def test_encerramento_keyboard_interrupt_persiste_dados(self):
        comandos = iter([
            "CREATE TABLE item (id INT);",
            "INSERT INTO item VALUES (42);",
        ])
        saidas = []

        def entrada(_prompt=""):
            try:
                return next(comandos)
            except StopIteration:
                raise KeyboardInterrupt from None

        main([self.caminho], entrada=entrada, saida=lambda t="": saidas.append(str(t)))
        self.assertEqual(saidas, ["OK", "OK 1"])

        entrada2, saida2, _, saidas2 = _simulador_io(["SELECT * FROM item;"])
        main([self.caminho], entrada=entrada2, saida=saida2)
        self.assertEqual(saidas2, ["id\n--\n42\n(1 linha)"])

    def test_arquivo_invalido_encerra_com_codigo_1(self):
        invalido = os.path.join(self.dir.name, "nao_minidb.db")
        with open(invalido, "wb") as f:
            f.write(b"INVALIDO" * 512)

        saidas = []
        with self.assertRaises(SystemExit) as ctx:
            main([invalido], entrada=lambda _="": "EXIT", saida=lambda t="": saidas.append(str(t)))

        self.assertEqual(ctx.exception.code, 1)
        self.assertTrue(saidas[0].startswith("Erro ao abrir "))
if __name__ == "__main__":
    unittest.main(verbosity=2)