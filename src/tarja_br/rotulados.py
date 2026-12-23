"""
Dados sem dígito verificador nem formato próprio: só valem com o rótulo colado.

Os padrões rodam sobre o texto em minúsculas e sem acento.
"""

import re
from collections.abc import Iterator

from .digitos import cpf_valido

_FIM = r"(?![0-9]|[./-][0-9])"

_SEM_LETRA = r"(?:(?![a-z_])|(?=ssp|detran|ifp|pc|dgpc))"

_RG = re.compile(
    r"(?<![a-z0-9])(?:rgs?|r\.\s?g|registro geral|identidade(?: civil)?|ci)(?![a-z])"
    r"(?:[^0-9.;\n]{0,25}(?<![a-z])numero (?:dele |dela )?(?:e|eh) )?"
    r"(?:[\s:.,()/|='\"\u00ba\u00b0-]"
    r"|(?<![a-z])(?:n|no|num|numero|e|o|a|eh|sob|de|do|da|dele|dela|cpf|rg|tbm|tambem|novo|digitalizado)(?![a-z])"
    r"){0,20}"
    r"(?P<valor>"
    # Um CPF pontuado depois de "RG e CPF:" não é o RG.
    r"(?![0-9]{3}\.[0-9]{3}\.[0-9]{3}-[0-9]{2})"
    r"(?:(?<![a-z])[a-z]{1,2}[-. ]{0,2})?"
    r"(?:[0-9]{1,3}(?:\.[0-9]{3}){1,3}|[0-9]{1,2}(?: [0-9]{3}){2}|[0-9]{5,13})"
    rf"(?:[ ]?-[ ]?[0-9x]{{1,2}}{_SEM_LETRA}| [0-9x](?![a-z0-9])|x{_SEM_LETRA})?"
    rf"){_FIM}{_SEM_LETRA}"
)

_DIA = r"(?:0?[1-9]|[12][0-9]|3[01])"
_MES = r"(?:0?[1-9]|1[0-2])"
_ANO = r"(?:19|20)[0-9]{2}"
_POR_EXTENSO = (
    r"(?:janeiro|fevereiro|mar[cç]o|abril|maio|junho|julho|agosto|setembro|outubro"
    r"|novembro|dezembro)"
)
_DATA = (
    rf"(?:{_DIA}\s?[/.-]\s{{0,3}}{_MES}\s?[/.-]\s{{0,3}}(?:{_ANO}|[0-9]{{2}})"
    rf"|{_DIA}[\u00bao]?\s+de\s+{_POR_EXTENSO}\s+(?:de\s+)?{_ANO}"
    rf"|{_ANO}-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12][0-9]|3[01])"
    rf"|(?:0[1-9]|[12][0-9]|3[01])(?:0[1-9]|1[0-2]){_ANO})"
)
_PESSOA = (
    r"titular|paciente|cliente|alun[oa]|segurad[oa]|beneficiari[oa]|autora?|requerente"
    r"|crianca|menor|dependente|filh[oa]|servidora?|candidat[oa]|funcionari[oa]"
)
# "Nascimento" sozinho é sobrenome: "João Nascimento 01/02/2024" não é aniversário.
# A linha pode quebrar entre "nascida" e "em 05/03/1987".
_ATE_A_DATA = r"(?:[^0-9.;\n]|\n(?=\s{0,3}(?:em|no dia|aos|dia)(?![a-z]))){0,45}"
_NASCIMENTO = re.compile(
    r"(?:(?<![a-z])(?:"
    r"(?:data|dt)\.?\s{0,3}(?:de\s|do\s|/|_)?\s{0,3}nasc(?:imento|to)?(?![a-z])[^0-9\n]{0,20}"
    r"|nasc\.?\s?:?|d\.?n\.?\s?:"
    # "Nascidos a partir de 2000" fala de um grupo, não de uma pessoa.
    r"|nascid[oa]s?(?:\s?\(a\))?(?![a-z])"
    r"(?![^0-9]{0,45}(?<![a-z])(?:apos|antes|ate|partir|entre|depois)(?![a-z]))"
    rf"{_ATE_A_DATA}"
    rf"|nasc(?:i|eu)(?![a-z]){_ATE_A_DATA}"
    rf"|nascimento d[oae] (?:{_PESSOA})(?: informad[oa]| completa)?\s?[:=]"
    r"|birth_?(?:date|day)?\s?[:=]"
    r")"
    r"|(?:^|[,;:|.()/{\"-]|\u2022|[ ]{2})[ ]{0,3}\"?nascimento\"?\s?[:=])"
    r"[\s:.|('\"-]{0,12}"
    rf"(?P<valor>{_DATA}){_FIM}",
    re.MULTILINE,
)


# Com o rótulo colado, vale até telefone que não existe: costuma ser erro de digitação.
_TELEFONE = re.compile(
    r"(?<![a-z])(?:telefones?|telefax|tel|fones?|celular|whatsapp|contato telefonico)(?![a-z])"
    r"(?: (?:de contato|do titular|fixo|celular))?(?: informado)?(?: (?:e|eh|para|no))?"
    r"[ .:=(\"']{0,4}"
    r"(?P<valor>(?:\+?55[ -]?)?(?:\([0-9]{2}\)|(?<=55 )[0-9]{2})[ -]?[0-9]{4,5}[ -]?[0-9]{4}"
    # De antes do oitavo dígito, comum em diário antigo.
    r"|(?:\(0?[0-9]{2,3}\)[ ]?)?[0-9]{3}[ -][0-9]{4})"
    rf"{_FIM}"
)

# Em minúscula e no meio da frase não é sobrenome: "RG 1234567, nascimento 05/11/1987".
_NASCIMENTO_MINUSCULO = re.compile(
    rf"(?:[,;(]|(?<!\w)e)\s{{1,3}}nascimento[\s:]{{1,3}}(?P<valor>{_DATA}){_FIM}"
)

# Com o rótulo colado, vale o número com um dígito a mais ou a menos e pontuação trocada.
_CPF_TORTO = re.compile(
    r"(?<![a-z])cpf(?:/[a-z]{2,4})?(?![a-z])[^0-9\n]{0,15}\n?"
    r"(?P<valor>(?:[0-9]{3}[ ]?[.,][ ]?){2}[0-9]{3}\s{0,3}[-,./]?\s{0,3}[0-9]{2}|[0-9]{10})"
    r"(?![0-9]|[./-][0-9])"
)
_CNPJ_TORTO = re.compile(
    r"(?<![a-z])cnpj(?:/[a-z]{2,4})?(?![a-z])[^0-9\n]{0,15}\n?"
    r"(?P<valor>[0-9]{1,3}\.?[0-9]{3,4}\.?[0-9]{3,4}/?[0-9]{3,5}\s{0,3}-\s{0,3}[0-9]{2,3})"
    r"(?![0-9]|[./-][0-9])"
)
_DOCUMENTO_CERTO = re.compile(
    r"[0-9]{3}\.[0-9]{3}\.[0-9]{3}-[0-9]{2}|[0-9]{2}\.[0-9]{3}\.[0-9]{3}/[0-9]{4}-[0-9]{2}"
)

_SEPARADOR_DE_CELULAS = re.compile(r"[\t;|,]")
_TITULOS = {
    "DATA_NASCIMENTO": re.compile(
        r"(?:(?:data|dt)[ _.]{0,2}(?:de |do )?)?nasc(?:imento|to)?\.?"
        r"|data_de_nascimento|birth_?date|aniversario"
    ),
    "RG": re.compile(r"(?:(?:n|no|n\.o|num|numero)\.? (?:do )?)?(?:rg|identidade)"),
}
_CELULAS = {
    "DATA_NASCIMENTO": re.compile(rf"(?P<valor>{_DATA})(?:[ t][0-9:.]+)?"),
    "RG": re.compile(
        r"(?P<valor>(?:[a-z]{1,2}[-. ]?)?[0-9][0-9. ]{3,13}(?:-?[0-9x]{1,2})?)"
        r"(?:[ /-]{1,3}[a-z/ -]{2,10})?"
    ),
}


def _em_coluna(base: str) -> Iterator[tuple[str, int, int]]:
    """Dados embaixo do título da coluna, em planilha ou CSV."""
    colunas: dict[int, str] = {}
    separador = ""
    posicao = 0
    for linha in base.splitlines(keepends=True):
        if colunas and separador not in linha:
            colunas = {}
        if not colunas and (m := _SEPARADOR_DE_CELULAS.search(linha)):
            separador = m[0]
            titulos = [c.strip(" \"'\r\n") for c in linha.split(separador)]
            colunas = {
                i: tipo
                for i, titulo in enumerate(titulos)
                for tipo, padrao in _TITULOS.items()
                if padrao.fullmatch(titulo)
            }
        elif colunas:
            inicio = posicao
            for i, celula in enumerate(linha.split(separador)):
                limpa = celula.strip(" \"'\r\n")
                if (tipo := colunas.get(i)) and (m := _CELULAS[tipo].fullmatch(limpa)):
                    comeco = inicio + celula.index(limpa)
                    yield tipo, comeco + m.start("valor"), comeco + m.end("valor")
                inicio += len(celula) + 1
        posicao += len(linha)


def rotulados(texto: str, base: str) -> Iterator[tuple[str, int, int]]:
    """Tipo e posição de cada RG e data de nascimento; `base` é o texto simplificado."""
    for m in _RG.finditer(base):
        if not cpf_valido(re.sub(r"[^0-9]", "", m["valor"])):
            yield "RG", *m.span("valor")
    for m in _TELEFONE.finditer(base):
        yield "TELEFONE", *m.span("valor")
    for m in _CPF_TORTO.finditer(base):
        if not _DOCUMENTO_CERTO.fullmatch(m["valor"]):
            yield "CPF", *m.span("valor")
    for m in _CNPJ_TORTO.finditer(base):
        digitos = len(re.sub(r"[^0-9]", "", m["valor"]))
        if 13 <= digitos <= 15 and not _DOCUMENTO_CERTO.fullmatch(m["valor"]):
            yield "CNPJ", *m.span("valor")
    datas = {m.span("valor") for m in _NASCIMENTO.finditer(base)}
    datas |= {m.span("valor") for m in _NASCIMENTO_MINUSCULO.finditer(texto)}
    for inicio, fim in datas:
        yield "DATA_NASCIMENTO", inicio, fim
    yield from _em_coluna(base)
