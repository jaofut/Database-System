import heapq
import os
import shutil
import struct
import tempfile

_TAG_NULO = 0
_TAG_INT = 1
_TAG_TEXTO = 2

_CABECALHO_REGISTRO = struct.Struct("<I")
_INT64 = struct.Struct("<q")


class _Desc:
    """Wrapper para inverter a ordenação de um valor em comparações."""

    __slots__ = ("valor",)

    def __init__(self, valor):
        self.valor = valor

    def __lt__(self, outro):
        return outro.valor < self.valor

    def __gt__(self, outro):
        return outro.valor > self.valor

    def __eq__(self, outro):
        return self.valor == outro.valor

    def __le__(self, outro):
        return outro.valor <= self.valor

    def __ge__(self, outro):
        return outro.valor >= self.valor


def _chave_ordenacao(linha, criterios):
    chave = []
    for indice, direcao in criterios:
        valor = linha[indice]
        if valor is None:
            chave.append((1, 0) if direcao == "ASC" else (0, 0))
        elif direcao == "ASC":
            chave.append((0, valor))
        else:
            chave.append((1, _Desc(valor)))
    return tuple(chave)


def _serializa_registro(linha):
    partes = []
    for valor in linha:
        if valor is None:
            partes.append(bytes((_TAG_NULO,)))
        elif type(valor) is int:
            partes.append(bytes((_TAG_INT,)) + _INT64.pack(valor))
        else:
            texto = str(valor).encode("utf-8")
            partes.append(bytes((_TAG_TEXTO,)) + _CABECALHO_REGISTRO.pack(len(texto)) + texto)
    return b"".join(partes)


def _desserializa_registro(payload):
    valores = []
    pos = 0
    fim = len(payload)
    while pos < fim:
        tag = payload[pos]
        pos += 1
        if tag == _TAG_NULO:
            valores.append(None)
        elif tag == _TAG_INT:
            valores.append(_INT64.unpack_from(payload, pos)[0])
            pos += _INT64.size
        elif tag == _TAG_TEXTO:
            tam = _CABECALHO_REGISTRO.unpack_from(payload, pos)[0]
            pos += _CABECALHO_REGISTRO.size
            valores.append(payload[pos:pos + tam].decode("utf-8"))
            pos += tam
        else:
            raise ValueError(f"Tag de registro temporário inválida: {tag}")
    return tuple(valores)


def _escreve_run(caminho, linhas_serializadas):
    with open(caminho, "wb") as arquivo:
        for payload in linhas_serializadas:
            arquivo.write(_CABECALHO_REGISTRO.pack(len(payload)))
            arquivo.write(payload)


def _le_run(caminho):
    with open(caminho, "rb") as arquivo:
        while True:
            cab = arquivo.read(_CABECALHO_REGISTRO.size)
            if not cab:
                break
            (tam,) = _CABECALHO_REGISTRO.unpack(cab)
            payload = arquivo.read(tam)
            if len(payload) != tam:
                raise EOFError("Registro temporário truncado durante leitura de run")
            yield _desserializa_registro(payload)


class OrdenadorExterno:
    """External Merge Sort em duas fases com runs temporários em disco."""

    def __init__(self, criterios, limite_bytes=65536, max_merge_ways=15, diretorio_base=None):
        if limite_bytes < 1:
            raise ValueError("limite_bytes deve ser positivo")
        self.criterios = list(criterios)
        self.limite_bytes = limite_bytes
        self.max_merge_ways = max(2, max_merge_ways)
        self.diretorio_base = diretorio_base
        self.runs_criados = 0
        self.passes_merge = 0
        self.ultimo_diretorio_temp = None

    def ordena(self, linhas):
        """Ordena um iterável de tuplas usando memória limitada e runs temporários."""
        self.runs_criados = 0
        self.passes_merge = 0
        self.ultimo_diretorio_temp = None

        chave = lambda linha: _chave_ordenacao(linha, self.criterios)
        tmpdir = None
        runs = []
        buffer = []
        buffer_bytes = 0

        try:
            for linha in linhas:
                payload = _serializa_registro(linha)
                tam_registro = _CABECALHO_REGISTRO.size + len(payload)

                if buffer and buffer_bytes + tam_registro > self.limite_bytes:
                    if tmpdir is None:
                        tmpdir = tempfile.mkdtemp(prefix="minidb_sort_", dir=self.diretorio_base)
                        self.ultimo_diretorio_temp = tmpdir
                    runs.append(self._despeja_run(tmpdir, buffer, chave))
                    buffer = []
                    buffer_bytes = 0

                buffer.append((linha, payload))
                buffer_bytes += tam_registro

            if not runs:
                if buffer:
                    somente_linhas = [linha for linha, _ in buffer]
                    somente_linhas.sort(key=chave)
                    for linha in somente_linhas:
                        yield linha
                return

            if buffer:
                runs.append(self._despeja_run(tmpdir, buffer, chave))
                buffer = []

            contador_pass = 0
            while len(runs) > self.max_merge_ways:
                self.passes_merge += 1
                novos_runs = []
                for inicio in range(0, len(runs), self.max_merge_ways):
                    lote = runs[inicio:inicio + self.max_merge_ways]
                    if len(lote) == 1:
                        novos_runs.append(lote[0])
                        continue
                    caminho_saida = os.path.join(
                        tmpdir, f"merge_{self.passes_merge}_{contador_pass}.run"
                    )
                    contador_pass += 1
                    fluxos = [_le_run(c) for c in lote]
                    _escreve_run(
                        caminho_saida,
                        (_serializa_registro(reg) for reg in heapq.merge(*fluxos, key=chave)),
                    )
                    novos_runs.append(caminho_saida)
                runs = novos_runs

            self.passes_merge += 1
            fluxos_finais = [_le_run(c) for c in runs]
            for reg in heapq.merge(*fluxos_finais, key=chave):
                yield reg
        finally:
            if tmpdir is not None and os.path.exists(tmpdir):
                shutil.rmtree(tmpdir, ignore_errors=True)

    def _despeja_run(self, tmpdir, buffer, chave):
        buffer.sort(key=lambda item: chave(item[0]))
        caminho = os.path.join(tmpdir, f"run_{self.runs_criados}.run")
        self.runs_criados += 1
        _escreve_run(caminho, (payload for _, payload in buffer))
        return caminho
