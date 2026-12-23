"""Renavam, chassi, passaporte, certidão, processo judicial e registro de estrangeiro."""

import re
from collections.abc import Iterator

from .digitos import certidao_valida, processo_valido, renavam_valido

_FIM = r"(?![0-9A-Za-z_]|[./-][0-9])"
# Do rótulo até o valor: "renavam nº: ", "passaporte brasileiro número ".
_ATE = r"[^0-9\n.;]{0,30}(?<![a-z0-9])"

# Sem I, O e Q, como manda a norma, e com o número de série no fim.
_VIN = r"(?=(?:[0-9]*[A-Z]){2})[A-HJ-NPR-Z0-9]{12}[0-9]{5}"
_CHASSI = re.compile(rf"(?<![0-9A-Za-z_./-])(?=[89]){_VIN}{_FIM}")
# Dos outros países, sem a cara de código de inscrição: "EDC20SSA123456789".
_CHASSI_QUALQUER = re.compile(
    rf"(?<![0-9A-Za-z_./-])(?=[89]|[1-7JKLSVWYZ][0-9A-Z]{{8}}(?![0-9]{{8}})){_VIN}{_FIM}"
)
_FALA_DE_CHASSI = re.compile(r"(?<![a-z])(?:chassis?|renava[mn])(?![a-z])")
_CHASSI_ROTULADO = re.compile(
    r"(?<![a-z])chassi(?![a-z])[^0-9\n.;]{0,25}?(?<![a-z0-9])"
    rf"(?P<valor>(?=[a-z]{{0,16}}[0-9])[0-9a-z]{{17}}){_FIM}"
)

_RENAVAM_ROTULADO = re.compile(
    rf"(?<![a-z])renava[mn](?![a-z]){_ATE}(?P<valor>[0-9]{{8,10}}-?[0-9]){_FIM}"
)
_RENAVAM = re.compile(rf"(?<![0-9A-Za-z_./-])[0-9]{{8,10}}-?[0-9]{_FIM}")
_PLACA = re.compile(r"(?<![A-Z0-9])[A-Z]{3}[ -]?[0-9][0-9A-J][0-9]{2}(?![A-Z0-9])")

_PASSAPORTE = re.compile(
    rf"(?<![a-z])(?:passaporte|passport){_ATE}"
    rf"(?P<valor>[a-z]{{1,2}}[ -]?[0-9]{{6,8}}|[0-9]{{8,9}}){_FIM}"
)
_ESTRANGEIRO = re.compile(
    r"(?<![a-z])(?:rne|rnm|crnm|registro nacional (?:de )?(?:estrangeiros?|migratorio))(?![a-z])"
    rf"{_ATE}(?P<valor>[a-z][ -]?[0-9]{{3}}\.?[0-9]{{3}}[0-9]?[ ]?-?[ ]?[0-9a-z]){_FIM}"
)

_CERTIDAO = re.compile(
    r"(?<![0-9A-Za-z_])(?<![0-9][./-])[0-9]{6}([ .]?)[0-9]{2}\1[0-9]{2}\1[0-9]{4}\1[0-9]\1"
    rf"[0-9]{{5}}\1[0-9]{{3}}\1[0-9]{{7}}[ .-]?[0-9]{{2}}{_FIM}"
)

_PROCESSO = re.compile(
    r"(?<![0-9A-Za-z_])(?<![0-9][./-])[0-9]{7}\s?-\s{0,3}[0-9]{2}\s?\.\s{0,3}[0-9]{4}\s?\."
    rf"\s{{0,3}}[0-9]\s?\.\s{{0,3}}[0-9]{{2}}\s?\.\s{{0,3}}[0-9]{{4}}{_FIM}"
)
_PROCESSO_ROTULADO = re.compile(
    rf"(?<![a-z])(?:processo|autos|acao){_ATE}(?P<valor>[0-9]{{20}}){_FIM}"
)


def _perto_de_placa(texto: str, inicio: int, valor: str) -> bool:
    """Com o hífen próprio do Renavam e uma placa no mesmo trecho."""
    if valor[-2] != "-" or re.search(
        r"(?i)crea\W{0,3}$", texto[max(0, inicio - 8) : inicio]
    ):
        return False
    return _PLACA.search(texto, max(0, inicio - 1000), inicio + 1000) is not None


def _numeros(valor: str) -> str:
    return re.sub(r"[^0-9]", "", valor)


def documentos(
    texto: str, base: str
) -> Iterator[tuple[int, str, int, int, bool | None]]:
    """Pontos, tipo, posição e validade; `base` é o texto em minúsculas sem acento."""
    for m in _CHASSI_ROTULADO.finditer(base):
        yield 8, "CHASSI", *m.span("valor"), None
    padrao = _CHASSI_QUALQUER if _FALA_DE_CHASSI.search(base) else _CHASSI
    veiculos = {m.start(): m.end() for m in padrao.finditer(texto)}
    for inicio, fim in veiculos.items():
        yield 6, "CHASSI", inicio, fim, None

    for m in _RENAVAM_ROTULADO.finditer(base):
        yield 8, "RENAVAM", *m.span("valor"), renavam_valido(_numeros(m["valor"]))
    # Sem rótulo, só na linha de um chassi ou de uma placa, como nas tabelas de leilão,
    # ou com o hífen próprio dele em um texto que cita uma placa.
    if veiculos or _PLACA.search(texto):
        de_veiculo = bool(veiculos) or "renava" in base
        posicao = 0
        for linha in texto.splitlines(keepends=True):
            perto = de_veiculo and (
                _PLACA.search(linha) or _CHASSI_QUALQUER.search(linha)
            )
            for m in _RENAVAM.finditer(linha):
                if (
                    perto or _perto_de_placa(texto, posicao + m.start(), m[0])
                ) and renavam_valido(_numeros(m[0])):
                    yield 1, "RENAVAM", posicao + m.start(), posicao + m.end(), True
            posicao += len(linha)

    for m in _PASSAPORTE.finditer(base):
        yield 8, "PASSAPORTE", *m.span("valor"), None
    for m in _ESTRANGEIRO.finditer(base):
        yield 8, "RNE", *m.span("valor"), None
    for m in _CERTIDAO.finditer(texto):
        valido = certidao_valida(_numeros(m[0]))
        if valido or m[1]:
            yield 9, "CERTIDAO", *m.span(), valido
    for m in _PROCESSO.finditer(texto):
        yield 9, "PROCESSO", *m.span(), processo_valido(_numeros(m[0]))
    for m in _PROCESSO_ROTULADO.finditer(base):
        if processo_valido(m["valor"]):
            yield 9, "PROCESSO", *m.span("valor"), True


TIPOS_DOCUMENTOS = ("RENAVAM", "CHASSI", "PASSAPORTE", "CERTIDAO", "RNE", "PROCESSO")
