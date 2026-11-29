import os
import sys

_DIRETORIO_ATUAL = os.path.dirname(os.path.abspath(__file__))
if _DIRETORIO_ATUAL not in sys.path:
    sys.path.insert(0, _DIRETORIO_ATUAL)

from catalogo import ErroSemantico 
from executor import MiniDB  
from parser import ErroSintatico  
from tokenizer import ErroLexico  

CAMINHO_PADRAO = "minidb.db"
PROMPT = "minidb> "


def resolve_caminho(args=None):
    if args:
        return args[0]
    return CAMINHO_PADRAO


class Sessao:

    def __init__(self, caminho_arquivo=CAMINHO_PADRAO):
        self.caminho_arquivo = caminho_arquivo
        self.db = None
        self.ativa = False

    def abre(self):
        self.db = MiniDB(self.caminho_arquivo)
        self.ativa = True
        return self.db

    def fecha(self):
        try:
            if self.db is not None:
                self.db.fecha()
        finally:
            self.db = None
            self.ativa = False


def inicia_sessao(caminho_arquivo=CAMINHO_PADRAO, saida=print):
    sessao = Sessao(caminho_arquivo)
    try:
        sessao.abre()
    except (ValueError, OSError) as erro:
        saida(f"Erro ao abrir '{caminho_arquivo}': {erro}")
        raise SystemExit(1) from erro
    return sessao


def executa_comando(sessao, linha):
    comando = linha.strip()
    if not comando:
        return None
    resultado = sessao.db.executa(comando)
    return str(resultado)


def executa_sessao(sessao, entrada=input, saida=print):
    try:
        while sessao.ativa:
            try:
                linha = entrada(PROMPT)
            except (EOFError, KeyboardInterrupt):
                break
            if linha.strip().rstrip(";").strip().upper() in ("EXIT", "QUIT"):
                saida("Sessão encerrada.")
                break
            try:
                resposta = executa_comando(sessao, linha)
                if resposta is not None:
                    saida(resposta)
            except (ErroLexico, ErroSintatico, ErroSemantico) as erro:
                saida(f"Erro: {erro}")
            except Exception as erro:
                saida(f"Erro: {erro}")
    finally:
        sessao.fecha()


def main(argv=None, entrada=input, saida=print):
    args = sys.argv[1:] if argv is None else argv
    caminho = resolve_caminho(args)
    sessao = inicia_sessao(caminho, saida=saida)
    executa_sessao(sessao, entrada=entrada, saida=saida)


if __name__ == "__main__":
    main()
