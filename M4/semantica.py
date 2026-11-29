from catalogo import (ErroSemantico, ESQUEMA_CATALOGO, TAMANHO_PAGINA, TAMANHO_CABECALHO,
                      descreve_colunas)

INT_MIN, INT_MAX = -(1 << 31), (1 << 31) - 1

def confere_valor(coluna, valor):
    nome, tipo, tam = coluna
    if tipo == "INT":
        if type(valor) is not int or not INT_MIN <= valor <= INT_MAX:
            raise ErroSemantico(f"coluna {nome} é INT (inteiro de 32 bits)")
    else:
        if type(valor) is not str or "\x00" in valor or len(valor.encode("utf-8")) > tam:
            raise ErroSemantico(f"coluna {nome} é CHAR({tam})")


def confere_create(catalogo, arvore):
    tabela, colunas = arvore["tabela"], arvore["colunas"]
    if tabela in catalogo.tabelas:
        raise ErroSemantico(f"tabela {tabela} já existe")
    limites = dict((nome, tam) for nome, _, tam in ESQUEMA_CATALOGO.colunas)
    if len(tabela.encode("utf-8")) > limites["nome"]:
        raise ErroSemantico(f"nome de tabela maior que {limites['nome']} bytes")
    vistos = set()
    for nome, tipo, tam in colunas:
        if nome in vistos:
            raise ErroSemantico(f"coluna {nome} repetida")
        vistos.add(nome)
        if tipo == "CHAR" and tam < 1:
            raise ErroSemantico(f"coluna {nome}: CHAR precisa de tamanho maior que zero")
    if sum(tam for _, _, tam in colunas) > TAMANHO_PAGINA - TAMANHO_CABECALHO:
        raise ErroSemantico("registro não cabe em uma página")
    if len(descreve_colunas(colunas).encode("utf-8")) > limites["colunas"]:
        raise ErroSemantico(f"descrição das colunas maior que {limites['colunas']} bytes")


def confere_insert(catalogo, arvore):
  
    primeira, esquema = catalogo.busca(arvore["tabela"])         
    valores = arvore["valores"]
    if len(valores) != len(esquema.colunas):                     
        raise ErroSemantico(f"esperava {len(esquema.colunas)} valores, vieram {len(valores)}")
    for coluna, valor in zip(esquema.colunas, valores):           
        confere_valor(coluna, valor)
    return primeira, esquema


class PlanoSelect:
    def __init__(
        self,
        primeira,
        esquema,
        projecao,
        nomes_colunas,
        filtro=None,
        order_by=None,
        group_by_indices=None,
        agregacoes=None,
        modo_agregado=False,
    ):
        self.primeira = primeira
        self.esquema = esquema
        self.projecao = projecao
        self.nomes_colunas = nomes_colunas
        self.filtro = filtro
        self.order_by = order_by
        self.group_by_indices = group_by_indices
        self.agregacoes = agregacoes or []
        self.modo_agregado = modo_agregado


def _resolve_agregacao(esquema, item):
    funcao = item["funcao"]
    alvo = item["alvo"]
    if alvo == "*":
        if funcao != "COUNT":
            raise ErroSemantico(f"{funcao} não aceita '*'")
        return funcao, None, f"{funcao}(*)"
    pos = esquema.posicao(alvo)
    if funcao == "SUM" and esquema.colunas[pos][1] != "INT":
        raise ErroSemantico(f"SUM só aceita coluna INT (coluna {alvo} é {esquema.colunas[pos][1]})")
    return funcao, pos, f"{funcao}({alvo})"


def confere_select(catalogo, arvore):
    primeira, esquema = catalogo.busca(arvore["tabela"])
    itens = arvore["colunas"]
    group_by = arvore.get("group_by")
    order_by_ast = arvore.get("order_by")

    filtro = None
    if arvore["where"] is not None:
        nome, valor = arvore["where"]
        posicao = esquema.posicao(nome)
        confere_valor(esquema.colunas[posicao], valor)
        filtro = (posicao, valor)

    tem_asterisco = itens == ["*"] or itens == [{"tipo": "asterisco"}]
    tem_agregacao = any(isinstance(i, dict) and i.get("tipo") == "agregacao" for i in itens)
    tem_group_by = group_by is not None
    modo_agregado = tem_group_by or tem_agregacao

    if not modo_agregado:
        if tem_asterisco:
            projecao = list(range(len(esquema.colunas)))
        else:
            projecao = [
                esquema.posicao(item["nome"] if isinstance(item, dict) else item)
                for item in itens
            ]
        nomes_colunas = [esquema.colunas[i][0] for i in projecao]

        order_by = None
        if order_by_ast is not None:
            order_by = []
            for criterio in order_by_ast:
                alvo = criterio["alvo"]
                if alvo["tipo"] != "coluna":
                    raise ErroSemantico("agregação em ORDER BY exige agrupamento")
                pos = esquema.posicao(alvo["nome"])
                order_by.append((pos, criterio["direcao"]))

        return PlanoSelect(
            primeira=primeira,
            esquema=esquema,
            projecao=projecao,
            nomes_colunas=nomes_colunas,
            filtro=filtro,
            order_by=order_by,
            modo_agregado=False,
        )

    if tem_asterisco:
        raise ErroSemantico("SELECT * não pode ser usado com GROUP BY ou agregações")

    if tem_group_by:
        group_by_indices = [esquema.posicao(nome) for nome in group_by]
    else:
        group_by_indices = []
    group_by_set = set(group_by_indices)

    agregacoes = []
    mapa_agreg = {}

    def registra_agregacao(item):
        funcao, pos, rotulo = _resolve_agregacao(esquema, item)
        chave = (funcao, pos)
        if chave not in mapa_agreg:
            mapa_agreg[chave] = len(group_by_indices) + len(agregacoes)
            agregacoes.append((funcao, pos, rotulo))
        return mapa_agreg[chave], rotulo

    projecao = []
    nomes_colunas = []
    for item in itens:
        if item["tipo"] == "coluna":
            pos = esquema.posicao(item["nome"])
            if not tem_group_by:
                raise ErroSemantico(f"coluna {item['nome']} exige GROUP BY")
            if pos not in group_by_set:
                raise ErroSemantico(f"coluna {item['nome']} deve estar no GROUP BY")
            projecao.append(group_by_indices.index(pos))
            nomes_colunas.append(item["nome"])
        elif item["tipo"] == "agregacao":
            idx, rotulo = registra_agregacao(item)
            projecao.append(idx)
            nomes_colunas.append(rotulo)

    order_by = None
    if order_by_ast is not None:
        order_by = []
        for criterio in order_by_ast:
            alvo = criterio["alvo"]
            if alvo["tipo"] == "coluna":
                pos = esquema.posicao(alvo["nome"])
                if pos not in group_by_set:
                    raise ErroSemantico(
                        f"coluna {alvo['nome']} em ORDER BY deve estar no GROUP BY"
                    )
                idx = group_by_indices.index(pos)
            else:
                idx, _ = registra_agregacao(alvo)
            order_by.append((idx, criterio["direcao"]))

    return PlanoSelect(
        primeira=primeira,
        esquema=esquema,
        projecao=projecao,
        nomes_colunas=nomes_colunas,
        filtro=filtro,
        order_by=order_by,
        group_by_indices=group_by_indices,
        agregacoes=agregacoes,
        modo_agregado=True,
    )
