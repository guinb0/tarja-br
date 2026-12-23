import re
from collections.abc import Callable
from dataclasses import dataclass

from . import digitos
from .documentos import TIPOS_DOCUMENTOS
from .locais import TIPOS_LOCAIS

# O valor pode vir colado no próprio rótulo: "CPF52998224725".
_ROTULO = (
    "(?i:"
    + "|".join(
        f"(?<={r})"
        for r in ("cpf", "cnpj", "cnh", "pis", "cns", "tel", "fone", "zap", "placa")
    )
    + ")"
)
_INI = rf"(?:(?<![0-9A-Za-z])|{_ROTULO})(?<![0-9][./-])"
_FIM = r"(?![0-9A-Za-z_]|[./-][0-9])"
# Separador folgado entre grupos; só é usado onde há dígito verificador ou contexto.
_SEP = r"(?:\s{0,3}[./-]\s{0,12}|[ ])?"
_SEP_OCR = r"(?:\s{0,3}[.,/-]\s{0,12}|[ ])?"
# Depois de um telefone pode vir outro, colado: "3333-4444/3333-4445".
_FIM_TELEFONE = r"(?!(?!(?i:e-?mail|fax))[A-Za-z_]|[0-9]|[.-][0-9]|/(?!\(?[0-9]{2}\)|[0-9]{4}(?![0-9]|[/.-][0-9])|[0-9]{2}[ .-]|[0-9]{4,5}-|[0-9]{8})[0-9])"
# Com a pontuação completa, uma palavra grudada não gera dúvida: "...-81Objeto".
_FIM_PONTUADO = r"(?![0-9]|[./-][0-9])"
_HIFEN = r"-\s{0,12}"

_DDD = r"(?:1[1-9]|2[12478]|3[1-578]|4[1-9]|5[1345]|6[1-9]|7[134579]|8[1-9]|9[1-9])"
_CELULAR = r"9[ .]?[0-9]{4}"
_LOCAL = rf"(?:{_CELULAR}|[2-5][0-9]{{3}})"

_TELEFONE = (
    r"tel|telefones?|fones?|fax|telefax|cel|celular(?:es)?|whats(?:app)?|zap|contatos?|contatar"
    r"|contate|contate-nos|lig(?:a|o|ar|am|ue|uei|uem|aram)|chama(?:r)?|chame"
    r"|me avis[ae]|retornar|recados?"
)
_PIS = r"pis|pasep|nis|nit"
_CNH = r"cnhs?|habilitacao|habilitad[oa]|carteira de motorista"
_TITULO = r"titulos? (?:de |do )?eleitor(?:al)?|titulo eleitoral|titulo"
_CNS = r"cns|cartao (?:nacional )?(?:de saude|do sus|sus)"
_MOVEL = r"9[6-9][0-9]{3}"
# Inclui celulares de antes do nono dígito: só com rótulo ou outro telefone ao lado.
_LOCAL_ANTIGO = rf"(?:{_CELULAR}|[2-9][0-9]{{3}})"
_QUEBRA = r"[ ]{0,3}\r?\n[ ]{0,12}"
_PERIODO = r"(?:19|20)[0-9]{2}[ ]?[ -][ ]?(?:19|20)[0-9]{2}(?![0-9])"
_TRACO = r"[ ]?-(?:[ ]?|\s{0,3}\n\s{0,12})"

# Prefixos de placa que quase sempre são sigla de norma ou documento.
_SIGLAS = "ISO|NBR|LEI|RDC|CID|ART|SEI|NFE|CEP|CPF|IEC|ABN|PLS|PEC|DEC|SUS|ANO|REF|COD|SKU|PED"


@dataclass(frozen=True)
class Detector:
    """
    ``forte`` tem a pontuação própria do documento e basta por si só.
    ``fraco`` é ambíguo: precisa de contexto ou, se ``dv_basta``, de dígito
    verificador correto.
    """

    tipo: str
    contexto: str
    forte: re.Pattern[str] | None = None
    fraco: re.Pattern[str] | None = None
    validar: Callable[[str], bool] | None = None
    dv_basta: bool = False


def _re(padrao: str, flags: int = 0, fim: str = _FIM) -> re.Pattern[str]:
    return re.compile(f"{_INI}(?:{padrao}){fim}", flags)


DETECTORES = (
    Detector(
        "CPF",
        r"cpfs?|c\.p\.f",
        forte=_re(
            rf"[0-9]{{3}}\.[0-9]{{3}}\.[0-9]{{3}}{_HIFEN}[0-9]{{2}}", fim=_FIM_PONTUADO
        ),
        fraco=_re(
            rf"[0-9]{{3}}{_SEP_OCR}[0-9]{{3}}{_SEP_OCR}[0-9]{{3}}{_SEP}[0-9]{{2}}"
            r"|[0-9](?:[ ][0-9]){10}"
            r"|[0-9]{2}\.[0-9]{3}\.[0-9]{3}-[0-9]{2}"
            r"|[0-9]{3}\.[0-9]{3}\.[0-9]{3}-[0-9]"
        ),
        validar=digitos.cpf_valido,
        dv_basta=True,
    ),
    Detector(
        "CNPJ",
        r"cnpjs?|c\.n\.p\.j",
        forte=_re(
            r"[0-9A-Z]{2}\.[0-9A-Z]{3}\.[0-9A-Z]{3}/[0-9A-Z]{4}"
            rf"{_HIFEN}[0-9]{{2}}",
            re.IGNORECASE,
            _FIM_PONTUADO,
        ),
        fraco=_re(
            rf"[0-9]{{2}}{_SEP_OCR}[0-9]{{3}}{_SEP_OCR}[0-9]{{3}}{_SEP}"
            rf"[0-9]{{4}}{_SEP}[0-9]{{2}}"
            r"|[0-9]{2}\.[0-9]{3}\.[0-9]{3}/[0-9]{4}-[0-9]"
        ),
        validar=digitos.cnpj_valido,
        dv_basta=True,
    ),
    Detector(
        "CNPJ",
        r"cnpjs?|c\.n\.p\.j",
        fraco=_re(r"(?=[0-9]*[A-Z])[0-9A-Z]{12}[0-9]{2}", re.IGNORECASE),
        validar=digitos.cnpj_valido,
    ),
    Detector(
        "CNH",
        _CNH,
        fraco=_re(r"[0-9]{11}"),
        validar=digitos.cnh_valida,
        dv_basta=True,
    ),
    Detector(
        "CNH",
        _CNH,
        fraco=_re(r"[0-9]{3}([ .])[0-9]{3}\1[0-9]{3}[ .-][0-9]{2}"),
        validar=digitos.cnh_valida,
    ),
    Detector(
        "TITULO_ELEITOR",
        _TITULO,
        fraco=_re(rf"[0-9]{{4}}{_SEP}[0-9]{{4}}{_SEP}[0-9]{{2}}{_SEP}[0-9]{{2}}"),
        validar=digitos.titulo_valido,
        dv_basta=True,
    ),
    # Sem o zero à esquerda, só com rótulo.
    Detector(
        "TITULO_ELEITOR",
        _TITULO,
        fraco=_re(r"[0-9]{3} [0-9]{4} [0-9]{4}|[0-9]{4} [0-9]{3} [0-9]{4}"),
        validar=digitos.titulo_valido,
    ),
    Detector(
        "PIS",
        _PIS,
        forte=_re(rf"[0-9]{{3}}\.[0-9]{{5}}\.[0-9]{{2}}{_HIFEN}[0-9]"),
        fraco=_re(r"[0-9]{11}|[0-9]{3}[. ][0-9]{5}[. ][0-9]{2}[-./ ][0-9]"),
        validar=digitos.pis_valido,
        dv_basta=True,
    ),
    # Um dígito verificador só deixa passar 9% dos números quaisquer, como os de
    # inscrição em concurso (000 0000000-0): fora do formato usual, exige rótulo.
    Detector(
        "PIS",
        _PIS,
        fraco=_re(
            rf"[0-9]{{3}}{_SEP}[0-9]{{5}}{_SEP}[0-9]{{2}}{_SEP}[0-9]"
            r"|[0-9]{3}\.[0-9]{4}\.[0-9]{3}-[0-9]"
        ),
        validar=digitos.pis_valido,
    ),
    Detector(
        "CNS",
        _CNS,
        fraco=_re(r"[0-9]{15}|[0-9]{3}([ .-])[0-9]{4}\1[0-9]{4}\1[0-9]{4}"),
        validar=digitos.cns_valido,
        dv_basta=True,
    ),
    Detector(
        "CNS",
        _CNS,
        fraco=_re(rf"[0-9]{{3}}{_SEP}[0-9]{{4}}{_SEP}[0-9]{{4}}{_SEP}[0-9]{{4}}"),
        validar=digitos.cns_valido,
    ),
    Detector(
        "TELEFONE",
        _TELEFONE,
        forte=re.compile(
            r"(?<![0-9A-Za-z_])(?:"
            rf"(?:\+?55[ .-]?)?\(0?{_DDD}\)(?:[ .-]|{_QUEBRA})?{_LOCAL_ANTIGO}(?:[ -]|\.[ ]?)?[0-9]{{4}}"
            rf"(?![0-9]|[.-][0-9])|(?:\+55[ .-]?{_DDD}[ .-]?{_LOCAL}[ .-]?[0-9]{{4}}"
            rf"|0?{_DDD}(?:[ .-]|[ ]?[)-][ ]{{0,3}}|[ ]{{2,3}})"
            rf"(?!{_PERIODO})(?:{_CELULAR}[ .-]|[2-5][0-9]{{3}}-)[0-9]{{4}}"
            rf"){_FIM_TELEFONE})"
        ),
        fraco=_re(
            rf"(?!{_PERIODO})(?:(?:55)?0?{_DDD}[ .-]?)?{_LOCAL_ANTIGO}"
            rf"(?:{_TRACO}|[ ]|\.[ ]?)?[0-9]{{4}}",
            fim=_FIM_TELEFONE,
        ),
    ),
    Detector(
        "TELEFONE",
        _TELEFONE,
        forte=_re(
            rf"9[ ]?[0-9]{{4}}{_TRACO}[0-9]{{4}}"
            rf"|(?:55)?{_DDD}{_MOVEL}-?[0-9]{{4}}"
            rf"|(?:0xx|0XX)?{_DDD}[ ./-]{_MOVEL}(?:{_TRACO}|[ .])?[0-9]{{4}}"
            rf"|(?:0xx|0XX){_DDD}[ .-]?{_LOCAL}[ .-]?[0-9]{{4}}"
            rf"|\({_DDD}\)[ ]?{_LOCAL}{_TRACO}[0-9]{{4}}"
            # Celular cortado pela coluna de uma tabela: o pedaço já identifica.
            rf"|\({_DDD}\)[ ]?9[0-9]{{4}}-?(?=[ ]{{2}}|[ ]?\n|$)",
            fim=_FIM_TELEFONE,
        ),
    ),
    Detector(
        "EMAIL",
        r"e-?mails?",
        forte=re.compile(
            r"(?<![\w.+%-])(?:\w\.)?(?:\w{1,20}')?[\w+%-]{1,64}(?:\.{1,2}[\w+%-]{1,64}){0,8}"
            r"(?:@[ ]?|[ ]@[ ])(?:[\w-]{1,63}\."
            # Endereço quebrado entre linhas: "ana@cidade." / "sp.gov.br".
            r"(?:\s{0,3}\n\s{0,12}(?=(?:[a-z]{2}\.)?(?:gov|com|org|edu|net)(?:\.br)?\b))?"
            r"){1,6}[A-Za-z]{2,24}(?![\w-])"
        ),
    ),
    Detector(
        "EMAIL",
        r"e-?mails?",
        forte=re.compile(
            r"(?<![\w.+%-])[\w.+%-]{1,64}[ ]?(?:\(at\)|\[at\]|[ ]arroba[ ])[ ]?"
            r"[\w-]{1,63}(?:(?:\.|[ ]?\(dot\)[ ]?|[ ]ponto[ ])[\w-]{2,63}){1,4}(?!\w)",
            re.IGNORECASE,
        ),
    ),
    Detector(
        "PLACA",
        r"placas?|carros?|veiculos?|motos?|motocicletas?|caminhao|automovel",
        forte=_re(
            rf"(?!(?:{_SIGLAS})-?[0-9])[A-Z]{{3}}(?:-?[0-9]{{4}}|[ -]?[0-9][A-J][0-9]{{2}})"
        ),
        # "Fiat Uno 2015" e "ano 2015" não são placas.
        fraco=_re(
            r"(?:(?<=placa )|(?![A-Z]{3}[ ](?:19|20)[0-9]{2}))"
            r"[A-Z]{3}[- ]?[0-9][0-9A-J][0-9]{2}",
            re.IGNORECASE,
        ),
    ),
)

# Telefone sozinho em uma célula: só vale se o documento falar de telefone e tiver
# vários assim. Períodos ("2019-2020") ficam de fora.
TELEFONE_EM_CELULA = re.compile(
    r"(?:^|(?<=[ ]{2})|(?<=[\t|;]))[ ]?"
    rf"(?P<numero>(?!{_PERIODO})[2-5][0-9]{{3}}-[0-9]{{4}}"
    rf"|{_DDD}[ ]?-[ ]?[2-5][0-9]{{7}})"
    r"(?=[ ]?(?:$|[ \t]{2}|[\t|;/]|[2-5][0-9]{3}-[0-9]{4}))",
    re.MULTILINE,
)
MINIMO_DE_CELULAS = 3

# Telefone embaixo de um cabeçalho "Telefone", mesmo sem pontuação. Datas coladas
# (20260131) ficam de fora.
TELEFONE_EM_COLUNA = re.compile(
    rf"(?<![^\s/;,])(?!{_PERIODO})(?!(?:19|20)[0-9]{{2}}(?:0[1-9]|1[0-2])[0-3][0-9](?!\d))"
    rf"(?:\(?{_DDD}\)?[ ]?-?[ ]?)?{_LOCAL_ANTIGO}[-.]?[0-9]{{4}}(?![^\s/;,])"
)

# Em uma lista, só o primeiro telefone costuma ter rótulo ou DDD:
# "(11) 3333-4444 / 3333-4445 e 3333-4446".
TELEFONE_SEGUINTE = re.compile(
    r"(?:\s{0,3}(?://?|[,;|]|e|ou)\s{0,3}|[ ]{1,3})"
    rf"(?P<numero>(?!{_PERIODO})(?:\(?{_DDD}\)?[ -]?)?{_LOCAL_ANTIGO}(?:{_TRACO}|[ .])[0-9]{{4}})"
    rf"{_FIM_TELEFONE}",
    re.IGNORECASE,
)

TIPOS = (
    *dict.fromkeys(d.tipo for d in DETECTORES),
    "RG",
    "DATA_NASCIMENTO",
    *TIPOS_LOCAIS,
    *TIPOS_DOCUMENTOS,
)
# Só são procurados quando pedidos: quem lê o documento costuma precisar deles.
OPCIONAIS = frozenset({"PROCESSO"})
