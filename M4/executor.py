from cache import Cache
from pager_indice import PagerIndice
from parser import analisa
from catalogo import (Catalogo, ASSINATURA, PAGINA_ASSINATURA, PAGINA_CATALOGO,
                      ESQUEMA_CATALOGO, TAMANHO_PAGINA, aloca_pagina, total_paginas,
                      le_registros, grava_registro)
from ordenacao_externa import OrdenadorExterno
import semantica

class AcumuladorGrupo:
    def __init__(self):
        self.contagem_linhas = 0
        self.contagens_colunas = {}
        self.somas_colunas = {}

    def adiciona(self, linha, agregacoes):
        self.contagem_linhas += 1
        for funcao, pos, _ in agregacoes:
            if funcao == "COUNT" and pos is not None:
                if linha[pos] is not None:
                    self.contagens_colunas[pos] = self.contagens_colunas.get(pos, 0) + 1
            elif funcao == "SUM":
                val = linha[pos]
                if val is not None:
                    atual = self.somas_colunas.get(pos)
                    self.somas_colunas[pos] = val if atual is None else atual + val

    def valor(self, funcao, pos):
        if funcao == "COUNT":
            return self.contagem_linhas if pos is None else self.contagens_colunas.get(pos, 0)
        return self.somas_colunas.get(pos)


class Resultado:

    def __init__(self, mensagem=None, colunas=None, linhas=None):
        self.mensagem = mensagem
        self.colunas = colunas
        self.linhas = linhas

    def __str__(self):
        if self.colunas is None:
            return self.mensagem
        tabela = [self.colunas] + [
            ["NULL" if v is None else str(v) for v in linha]
            for linha in self.linhas
        ]
        larguras = [max(len(l[i]) for l in tabela) for i in range(len(self.colunas))]
        fmt = lambda l: " | ".join(c.ljust(w) for c, w in zip(l, larguras)).rstrip()
        saida = [fmt(tabela[0]), "-+-".join("-" * w for w in larguras)]
        saida += [fmt(l) for l in tabela[1:]]
        saida.append(f"({len(self.linhas)} linha{'' if len(self.linhas) == 1 else 's'})")
        return "\n".join(saida)


class MiniDB:
    def __init__(self, caminho, capacidade=16, limite_ordenacao_bytes=None):
        self.pager = PagerIndice(caminho)
        self.cache = Cache(self.pager, capacidade)
        self.limite_ordenacao_bytes = (
            capacidade * TAMANHO_PAGINA
            if limite_ordenacao_bytes is None
            else limite_ordenacao_bytes
        )
        if total_paginas(self.pager) == 0:
            self._cria_arquivo()
        elif self.cache_le_assinatura() != ASSINATURA:
            self.pager.fecha()
            raise ValueError(f"{caminho} não é um arquivo do MiniDB")
        self.catalogo = Catalogo(self.cache)

    def _cria_arquivo(self):
        self.pager.aloca(PAGINA_ASSINATURA)
        self.pager.escreve(PAGINA_ASSINATURA, ASSINATURA)
        pagina = aloca_pagina(self.pager, ESQUEMA_CATALOGO.tamanho)
        assert pagina == PAGINA_CATALOGO
        self.pager.sync()

    def cache_le_assinatura(self):
        frame = self.cache.fixa(PAGINA_ASSINATURA)
        self.cache.solta(PAGINA_ASSINATURA)
        return frame[:len(ASSINATURA)]


    def executa(self, sql):
        arvore = analisa(sql)                                 
        if arvore["op"] == "CREATE":
            semantica.confere_create(self.catalogo, arvore)    
            primeira = aloca_pagina(self.pager, sum(t for _, _, t in arvore["colunas"]))  
            self.catalogo.registra(arvore["tabela"], primeira, arvore["colunas"])
            return Resultado("OK")
        if arvore["op"] == "INSERT":
            primeira, esquema = semantica.confere_insert(self.catalogo, arvore)  
            grava_registro(self.cache, self.pager, primeira, esquema, arvore["valores"])  
            return Resultado("OK 1")
        if arvore["op"] == "SELECT":
            plano = semantica.confere_select(self.catalogo, arvore)
            registros = (
                linha
                for linha in le_registros(self.cache, plano.primeira, plano.esquema)
                if plano.filtro is None or linha[plano.filtro[0]] == plano.filtro[1]
            )
            if plano.modo_agregado:
                registros = self._executa_agregacao(registros, plano)
            if plano.order_by is not None:
                max_ways = max(2, self.cache.cap - 1)
                ordenador = OrdenadorExterno(
                    plano.order_by,
                    limite_bytes=self.limite_ordenacao_bytes,
                    max_merge_ways=max_ways,
                )
                registros = ordenador.ordena(registros)
            linhas = [tuple(linha[i] for i in plano.projecao) for linha in registros]
            return Resultado(colunas=plano.nomes_colunas, linhas=linhas)

    def _executa_agregacao(self, registros, plano):
        grupos = {}
        indices_grupo = plano.group_by_indices or []
        for linha in registros:
            chave = tuple(linha[i] for i in indices_grupo)
            acc = grupos.get(chave)
            if acc is None:
                acc = AcumuladorGrupo()
                grupos[chave] = acc
            acc.adiciona(linha, plano.agregacoes)

        if not grupos and not indices_grupo:
            grupos[()] = AcumuladorGrupo()

        for chave, acc in grupos.items():
            valores_agreg = tuple(
                acc.valor(funcao, pos) for funcao, pos, _ in plano.agregacoes
            )
            yield chave + valores_agreg

    def descarrega(self):
        self.cache.descarrega()

    def fecha(self):
        self.descarrega()
        self.pager.fecha()
