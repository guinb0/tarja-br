"""Endereço, CEP, conta bancária, chave Pix aleatória e cartão."""

import re
from collections.abc import Iterator

from .digitos import luhn_valido

_FIM = r"(?![0-9A-Za-z_]|[./-][0-9])"
_FIM_DE_FRASE = r"(?![0-9A-Za-z_]|[.,/-][0-9])"

_CEP = re.compile(rf"(?<![0-9A-Za-z_./-])[0-9]{{2}}\.?[0-9]{{3}}-[0-9]{{3}}{_FIM}")
_CEP_ROTULADO = re.compile(
    r"(?<![a-z])ceps?(?![a-z])(?:(?!tel|fone|fax|cel)[^0-9\n.;]|\.(?=[ :])){0,20}"
    rf"(?P<valor>[0-9]{{2}}\.?[0-9]{{3}}(?:[ ]?[-.]?[ ]?|-\s{{0,12}})[0-9]{{3}}){_FIM}"
)

_ESPACO = r"(?:[ ]{1,2}|[ ]?\r?\n[ ]{0,8}(?=\S))"
_VIA = (
    r"(?:(?i:rua|avenida|travessa|alameda|rodovia|estrada|pra[c\u00e7]a|beco|viela|ladeira"
    r"|servid[a\u00e3]o|loteamento)(?![\w.])"
    r"|(?:Largo|LARGO|Passagem|PASSAGEM|Via|VIA|Viaduto|VIADUTO)(?!\w)"
    r"|(?:[Aa]v|AV)(?:\.|(?=[ ][A-Z\u00c0-\u00dd]))"
    r"|(?:[Tt]rav|TRAV|[Tt]v|TV|[Aa]l|AL|[Rr]od|ROD|[Ee]str|ESTR|[Pp][c\u00e7]a?|P[C\u00c7]A?)\."
    r"|[Rr]\.)"
)
_LIGA = r"(?:d[aeo]s?|e)"
_PALAVRA = r"(?!(?i:tel|telefones?|fones?|fax|cep|celular|cidade|munic[i\u00ed]pio|bairro|e-?mail|cpf|cnpj)(?!\w))(?:[A-Z\u00c0-\u00dd]\w{0,4}\.|[A-Z\u00c0-\u00dd][\w'\u00ba\u00aa]{0,24}(?:-[ \n]{1,2}[a-z\u00df-\u00ff]{2,15})?|[0-9]{1,4}[\u00ba\u00aa]?(?![\w/-]))"
_NOME = (
    rf"(?:{_LIGA}[ ])?{_PALAVRA}(?:{_ESPACO}(?:{_LIGA}{_ESPACO})?{_PALAVRA}){{0,7}}?"
)
_NOME_LIVRE = r"[\w'\u00ba\u00aa]{1,25}\.?(?:[ ]{1,2}[\w'\u00ba\u00aa]{1,25}\.?){0,7}?"
_MES = r"(?:jan|fev|mar|abr|mai|jun|jul|ago|set|out|nov|dez)[a-z\u00e7]{0,7}"
_NUMERO = (
    r"(?:(?i:km)[ ]?)?(?:[0-9]{1,2}\.[0-9]{3}|[0-9]{1,5})(?:[ -]?[A-Z](?![\w]))?"
    rf"(?![0-9A-Za-z_]|[.,/][0-9]|-[0-9]{{2}}|[ ]?%|[ ](?i:de[ ])?(?i:{_MES})(?!\w))"
)
_SEM_NUMERO = r"(?i:s[/.]?[ ]?n(?:[\u00ba\u00b0]|\b)|sem n[u\u00fa]mero)\.?"
_MARCA = r"(?i:n(?:\.?[\u00ba\u00b0]s?|[o.]{1,2}(?![A-Za-z_])|(?=[ ]?[0-9])|[u\u00fa]mero(?!\w))[ .:]{0,3})"
_QUADRA = r"(?i:(?:quadra|qd|lote|lt)\.?[ ]?(?:[0-9]{1,5}[a-z]?|[a-z]))(?!\w)"
_SEPARADOR = rf"(?:[ ]?[,;-][ ]?{_ESPACO}?{_MARCA}?|{_ESPACO}{_MARCA})"
_COMPLEMENTO = (
    r"(?:[ ]{0,2}[,;/-]?[ ]{0,2}(?i:"
    r"(?:apartamento|apto|apt|ap|bloco|bl|casa|sala|sl|conjunto|conj|cj|quadra|qd|lote|lt"
    r"|loja|lj|torre|andar|box|galp[a\u00e3]o)\.?[ ]?(?:n[\u00ba.o]{1,2}[ ]?)?(?:[0-9]{1,5}[a-z]?|[a-z])(?!\w)"
    r"|[0-9]{1,2}[\u00ba\u00b0o][ ]andar|fundos(?!\w)|t[e\u00e9]rreo(?!\w)|cobertura(?!\w)))"
)
_BAIRRO = (
    r"(?:[ ]{0,2}[,;-][ ]{0,2}(?:(?i:bairro)[ :]{0,3}"
    rf"{_PALAVRA}(?:[ ](?:{_LIGA}[ ])?{_PALAVRA}){{0,3}}"
    r"|(?:Centro|CENTRO)(?!\w)"
    r"|(?:Jardim|JARDIM|Jd\.?|JD\.?|Vila|VILA|Parque|PARQUE|Pq\.?|Residencial|RESIDENCIAL|Setor|SETOR|Conjunto|CONJUNTO)"
    rf"(?:[ ](?:{_LIGA}[ ])?{_PALAVRA}){{1,3}}))"
)
_RESTO = rf"{_COMPLEMENTO}{{0,4}}{_BAIRRO}?{_COMPLEMENTO}{{0,2}}"
_ENDERECO = re.compile(
    rf"(?<![\w.]){_VIA}[ ]{{0,2}}(?:"
    rf"{_NOME}(?:{_SEPARADOR}(?:{_NUMERO}|{_SEM_NUMERO}|{_QUADRA})|{_ESPACO}(?:{_NUMERO}|{_SEM_NUMERO}|{_QUADRA}))"
    rf"|{_NOME_LIVRE}(?:[ ]?,[ ]?{_MARCA}?|[ ]{_MARCA})(?:{_NUMERO}|{_SEM_NUMERO}|{_QUADRA})"
    rf"){_RESTO}"
)
# "R. Souza, 2010" é citação de livro; "R. Souza, 210" é rua.
_CITACAO = re.compile(r"[Rr]\.[^0-9,]{1,60},?[ ](?:1[5-9]|20)[0-9]{2}(?![0-9])")
# Sem número, só com uma palavra que anuncie o endereço.
_ENDERECO_ANUNCIADO = re.compile(
    r"(?i:endere[c\u00e7]o|logradouro|resid(?:e|ente|\u00eancia|encia)|domiciliad[oa]|mora(?:dora?)?)(?!\w)"
    r"[^\n0-9.;]{0,30}?(?<!\w)"
    rf"(?P<valor>{_VIA}[ ]{{0,2}}(?:{_LIGA}[ ])?{_PALAVRA}(?:[ ]{{1,2}}(?:{_LIGA}[ ]{{1,2}})?{_PALAVRA}){{0,7}})"
)
# Depois do endereço, oito dígitos seguidos são o CEP.
_CEP_SEGUINTE = re.compile(rf"[^0-9\n]{{0,40}}(?:\n[ ]?)?(?P<valor>[0-9]{{8}}){_FIM}")

_LIGACAO = r"(?:[ :.=\"'()\u00ba\u00b0-]|\r?\n|(?<![a-z])(?:n|no|numero|e|eh|a|o|da|do|de(?= (?:n[o.\u00ba\u00b0]|numero)))(?![a-z])){0,12}"
_CONTA = re.compile(
    r"(?<![a-z])(?:"
    r"(?:agencia|agency(?:_number)?|ag\.?(?=[ ]?[:0-9n]))(?![a-z])"
    rf"{_LIGACAO}(?P<agencia>[0-9]{{3,5}}(?:[ ]?-[ ]?[0-9x](?![0-9]))?)"
    r"|(?:conta(?:[ -](?:corrente|poupanca|bancaria|salario|de deposito))?|account_number)(?![a-z])"
    rf"{_LIGACAO}(?P<conta>[0-9][0-9.]{{1,14}}[ ]?-[ ]?[0-9x]{{1,2}}|[0-9]{{5,13}})"
    r"|(?:c/c|cc|c\.c\.?|c/p|cp)(?![a-z])"
    rf"{_LIGACAO}(?P<curta>[0-9][0-9.]{{2,14}}-[0-9x]{{1,2}})"
    r"|(?:agencia|ag\.?)[ ]?(?:e|/)[ ]?(?:conta(?: corrente)?|c/c|cc)[ :]{0,3}"
    r"(?P<ambas>[0-9]{3,5}(?:-[0-9x])?[ ]?[/|][ ]?[0-9][0-9.]{2,14}(?:-[0-9x]{1,2})?)"
    rf"){_FIM_DE_FRASE}"
)

_UUID = re.compile(
    r"(?<![\w/={-])[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}(?![\w-])", re.IGNORECASE
)
_PIX = re.compile(r"(?<![a-z])pix(?![a-z])")
# Identificador de sistema, e não chave Pix: "request_id: 9256e326-...".
_IDENTIFICADOR = re.compile(
    r"(?:(?<![a-z])(?:[a-z]+[_-])?(?:uuid|guid|id|job|task|tarefa|pod|log|evento|event|ticket|pedido|lote|registro|trace|request|session|sessao|token|hash|commit"
    r"|arquivo|protocolo|versao|build|dispositivo)[\"'\u201d]?[ ]?(?:[:=#][ ]?)?[\"'{(\u201c]?"
    r"|https?:\S{0,200}|[\\?&]\S{0,80})$"
)

# Bandeiras: Visa, Mastercard, Elo, Hipercard, Discover, Diners e Amex.
_CARTAO = re.compile(
    r"(?<![0-9A-Za-z_])(?<![0-9][ ./-])(?:[2-6][0-9]{3}([ .-])[0-9]{4}\1[0-9]{4}\1[0-9]{4}"
    rf"|3[47][0-9]{{2}}([ .-])[0-9]{{6}}\2[0-9]{{5}}){_FIM}(?![ ][0-9])"
)
# Sem dígito verificador correto, só estes prefixos: "3333 4444" são telefones e
# "2019 2020 2021 2022" são anos.
_PREFIXO_DE_CARTAO = re.compile(r"4|5[0-5]|2[2-7]|6[0-5]|3[47]")
_NUMERO_DE_OUTRA_COISA = re.compile(
    r"(?<![a-z])(?:protocolo|processo|pedido|boleto|rastreio|nota fiscal|nf-?e?|contrato"
    r"|chave de acesso|linha digitavel|codigo de barras)[^0-9a-z\n]{0,4}"
    r"(?:(?:n|no|numero|e|eh)[^0-9a-z\n]{1,4}){0,2}$"
)
_CARTAO_ROTULADO = re.compile(
    r"(?<![a-z])cartao(?![a-z])(?! (?:nacional|do sus|sus|de saude|cnpj))[^0-9\n]{0,40}"
    rf"(?P<valor>[0-9]{{4}}(?:[ .-]?[0-9]{{4}}){{3}}|3[47][0-9]{{13}}){_FIM}"
)


def locais(texto: str, base: str) -> Iterator[tuple[int, str, int, int, bool | None]]:
    """Pontos, tipo, posição e validade; `base` é o texto em minúsculas sem acento."""
    enderecos = {}
    for m in _ENDERECO.finditer(texto):
        if not _CITACAO.match(m[0]):
            enderecos[m.start()] = m.end()
    for m in _ENDERECO_ANUNCIADO.finditer(texto):
        enderecos.setdefault(m.start("valor"), m.end("valor"))
    for inicio, fim in enderecos.items():
        yield 3, "ENDERECO", inicio, fim, None
        if seguinte := _CEP_SEGUINTE.match(texto, fim):
            yield -1, "CEP", *seguinte.span("valor"), None
    for m in _CEP.finditer(texto):
        yield 3, "CEP", *m.span(), None
    for m in _CEP_ROTULADO.finditer(base):
        yield 8, "CEP", *m.span("valor"), None
    for m in _CONTA.finditer(base):
        yield 8, "CONTA_BANCARIA", *m.span(m.lastgroup or 0), None
    fala_de_pix = _PIX.search(base) is not None
    for m in _UUID.finditer(texto):
        antes = base[max(0, m.start() - 200) : m.start()]
        if fala_de_pix or not _IDENTIFICADOR.search(antes):
            yield 8, "CHAVE_PIX", *m.span(), None
    for m in _CARTAO.finditer(texto):
        if luhn_valido(re.sub(r"[^0-9]", "", m[0])):
            yield 6, "CARTAO", *m.span(), True
        elif (
            (m[1] or m[2]) != "."
            and _PREFIXO_DE_CARTAO.match(m[0])
            and not _NUMERO_DE_OUTRA_COISA.search(
                base[max(0, m.start() - 40) : m.start()]
            )
        ):
            yield 2, "CARTAO", *m.span(), False
    for m in _CARTAO_ROTULADO.finditer(base):
        valido = luhn_valido(re.sub(r"[^0-9]", "", m["valor"]))
        yield 8, "CARTAO", *m.span("valor"), valido


TIPOS_LOCAIS = ("ENDERECO", "CEP", "CONTA_BANCARIA", "CHAVE_PIX", "CARTAO")
