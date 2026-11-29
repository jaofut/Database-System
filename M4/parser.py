from tokenizer import tokenizer

class Parser:
    def __init__(self, tokens):
        self.tokens = tokens
        self.i = 0
    def olha(self):
        return self.tokens[self.i]
    def aceita(self, tipo, valor):
        if self.tokens[self.i] == (tipo, valor):
            self.i += 1
            return True
        return False
    def espera(self, tipo, valor=None):
        t, v = self.tokens[self.i]
        if t != tipo or (valor is not None and v != valor):
            raise ErroSintatico(f"esperava {valor or tipo}, veio {v!r}")
        self.i += 1
        return v
    def valor(self):
        t, v = self.olha()
        if t == "NUMERO":
            self.i += 1
            return self.inteiro(v)
        if t == "TEXTO":
            self.i += 1
            return v
        raise ErroSintatico(f"esperava valor, veio {v!r}")

    def inteiro(self, texto):
        
        try:
            return int(texto)
        except ValueError:
            raise ErroSintatico(f"número inválido {texto!r}") from None

    def comando(self):
        _, v = self.olha()
        if v == "CREATE":   arvore = self.create()
        elif v == "INSERT": arvore = self.insert()     
        elif v == "SELECT": arvore = self.select()
        else: raise ErroSintatico(f"comando desconhecido {v!r}")
        self.aceita("SIMBOLO", ";")
        self.espera("FIM")                            
        return arvore
    
    def create(self):
        self.espera("PALAVRA", "CREATE")
        self.espera("PALAVRA", "TABLE")
        tabela = self.espera("NOME")
        self.espera("SIMBOLO", "(")
        colunas = [self.coluna()]
        while self.aceita("SIMBOLO", ","):
            colunas.append(self.coluna())
        self.espera("SIMBOLO", ")")
        return {"op": "CREATE", "tabela": tabela, "colunas": colunas}

    def coluna(self):
        nome = self.espera("NOME")
        if self.aceita("PALAVRA", "INT"):
            return (nome, "INT", 4)
        self.espera("PALAVRA", "CHAR")
        self.espera("SIMBOLO", "(")
        n = self.inteiro(self.espera("NUMERO"))
        self.espera("SIMBOLO", ")")
        return (nome, "CHAR", n)
    
    def _agregacao(self):
        _, funcao = self.olha()
        self.i += 1
        self.espera("SIMBOLO", "(")
        if self.aceita("SIMBOLO", "*"):
            if funcao == "SUM":
                raise ErroSintatico("SUM não aceita '*'")
            alvo = "*"
        else:
            alvo = self.espera("NOME")
        self.espera("SIMBOLO", ")")
        return {"tipo": "agregacao", "funcao": funcao, "alvo": alvo}

    def _item_projecao(self):
        t, v = self.olha()
        if t == "PALAVRA" and v in ("COUNT", "SUM"):
            return self._agregacao()
        return {"tipo": "coluna", "nome": self.espera("NOME")}

    def _criterio_ordenacao(self):
        t, v = self.olha()
        if t == "PALAVRA" and v in ("COUNT", "SUM"):
            alvo = self._agregacao()
        else:
            alvo = {"tipo": "coluna", "nome": self.espera("NOME")}
        direcao = "ASC"
        if self.aceita("PALAVRA", "ASC"):
            direcao = "ASC"
        elif self.aceita("PALAVRA", "DESC"):
            direcao = "DESC"
        return {"alvo": alvo, "direcao": direcao}

    def select(self):
        self.espera("PALAVRA", "SELECT")
        if self.aceita("SIMBOLO", "*"):
            colunas = [{"tipo": "asterisco"}]
        else:
            colunas = [self._item_projecao()]
            while self.aceita("SIMBOLO", ","):
                colunas.append(self._item_projecao())
        self.espera("PALAVRA", "FROM")
        tabela = self.espera("NOME")
        where = None
        if self.aceita("PALAVRA", "WHERE"):
            coluna = self.espera("NOME")
            self.espera("SIMBOLO", "=")
            where = (coluna, self.valor())
        group_by = None
        if self.aceita("PALAVRA", "GROUP"):
            self.espera("PALAVRA", "BY")
            group_by = [self.espera("NOME")]
            while self.aceita("SIMBOLO", ","):
                group_by.append(self.espera("NOME"))
        order_by = None
        if self.aceita("PALAVRA", "ORDER"):
            self.espera("PALAVRA", "BY")
            order_by = [self._criterio_ordenacao()]
            while self.aceita("SIMBOLO", ","):
                order_by.append(self._criterio_ordenacao())
        return {
            "op": "SELECT",
            "colunas": colunas,
            "tabela": tabela,
            "where": where,
            "group_by": group_by,
            "order_by": order_by,
        }
    def insert(self):
        self.espera("PALAVRA", "INSERT")
        self.espera("PALAVRA", "INTO")
        tabela = self.espera("NOME")
        self.espera("PALAVRA", "VALUES")
        self.espera("SIMBOLO", "(")
        valores = [self.valor()]
        while self.aceita("SIMBOLO", ","):
            valores.append(self.valor())
        self.espera("SIMBOLO", ")")
        return {"op": "INSERT", "tabela": tabela, "valores": valores}
class ErroSintatico(Exception):
        """Exceção lançada quando ocorre erro sintático no comando"""


def analisa(sql):                                
    return Parser(tokenizer.tokeniza(sql)).comando()
