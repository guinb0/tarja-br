"""Extrai o texto de documentos, só com a biblioteca padrão (roda no navegador)."""

import io
import posixpath
import re
import zipfile
from collections.abc import Iterator
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation
from email import message_from_bytes, policy
from html.parser import HTMLParser
from xml.etree import ElementTree as ET

# Um arquivo pequeno pode se expandir até travar a aba.
MAXIMO_ABERTO = 200 * 1024 * 1024

_SEM_IMAGENS = "As imagens do arquivo ficaram de fora do PDF."


class NaoSuportado(Exception):
    """A mensagem é mostrada ao usuário."""


def ler(dados: bytes) -> tuple[str, list[str]]:
    """Devolve o texto e os avisos sobre o que não foi lido."""
    if dados.startswith(b"PK\x03\x04"):
        return _ler_zip(dados)
    if dados.startswith(b"\xd0\xcf\x11\xe0"):
        raise NaoSuportado(
            "Este arquivo é do Office antigo ou tem senha. "
            "Salve como .docx, .xlsx ou PDF sem senha."
        )
    if dados.startswith(b"{\\rtf"):
        return _rtf(dados), [_SEM_IMAGENS] if b"\\pict" in dados else []
    texto = _decodificar(dados)
    if re.match(
        r"\s*(?:<!doctype html|<html|<\?xml[^>]*>\s*<html)", texto, re.IGNORECASE
    ):
        return _html(texto), [_SEM_IMAGENS] if "<img" in texto.lower() else []
    if re.match(r"(?:[A-Za-z][A-Za-z0-9-]*: .*\r?\n(?:[ \t].*\r?\n)*){3,}", texto) and (
        re.search(r"^(?:from|de): ", texto, re.IGNORECASE | re.MULTILINE)
        and re.search(
            r"^(?:mime-version|message-id|received): ",
            texto,
            re.IGNORECASE | re.MULTILINE,
        )
    ):
        return _email(dados)
    return texto, []


def _decodificar(dados: bytes) -> str:
    if dados.startswith((b"\xff\xfe", b"\xfe\xff")):
        return dados.decode("utf-16", errors="replace")
    if b"\0" in dados[:8000]:
        raise NaoSuportado(
            "Não sei ler este tipo de arquivo. "
            "Funciona com PDF, foto, Word, Excel, PowerPoint, LibreOffice e texto."
        )
    try:
        return dados.decode("utf-8-sig")
    except UnicodeDecodeError:
        return dados.decode("cp1252", errors="replace")


# --- Office e LibreOffice: XML dentro de um zip ---


def _nome(elemento: ET.Element) -> str:
    return elemento.tag.rpartition("}")[2] if isinstance(elemento.tag, str) else ""


def _atributo(elemento: ET.Element, nome: str) -> str:
    for chave, valor in elemento.attrib.items():
        if chave.rpartition("}")[2] == nome:
            return valor
    return ""


def _numero(nome: str) -> int:
    return int(re.sub(r"\D", "", posixpath.basename(nome)) or 0)


def _ler_zip(dados: bytes) -> tuple[str, list[str]]:
    try:
        pacote = zipfile.ZipFile(io.BytesIO(dados))
    except zipfile.BadZipFile:
        raise NaoSuportado("O arquivo está danificado.") from None
    if sum(i.file_size for i in pacote.infolist()) > MAXIMO_ABERTO:
        raise NaoSuportado("O conteúdo do arquivo é grande demais.")
    nomes = set(pacote.namelist())
    try:
        if "word/document.xml" in nomes:
            texto = _docx(pacote)
        elif "xl/workbook.xml" in nomes:
            texto = _xlsx(pacote)
        elif "ppt/presentation.xml" in nomes:
            texto = _pptx(pacote)
        elif "content.xml" in nomes:
            texto = "\n".join(_odf(ET.fromstring(pacote.read("content.xml"))))
            if "styles.xml" in nomes:
                bordas = "\n".join(_odf(ET.fromstring(pacote.read("styles.xml"))))
                texto = f"{bordas}\n\n{texto}" if bordas.strip() else texto
        else:
            raise NaoSuportado(
                "Arquivo compactado: extraia e abra um documento de cada vez."
            )
    except (ET.ParseError, KeyError, RuntimeError, zipfile.BadZipFile):
        raise NaoSuportado("O arquivo está danificado ou tem senha.") from None
    imagem = any(re.search(r"(?:media|Pictures)/.", n) for n in nomes)
    return texto, [_SEM_IMAGENS] if imagem else []


def _texto_docx(elemento: ET.Element) -> str:
    partes = []
    for filho in elemento:
        nome = _nome(filho)
        if nome == "t":
            partes.append(filho.text or "")
        elif nome == "tab":
            partes.append("\t")
        elif nome in ("br", "cr"):
            partes.append("\n")
        elif nome == "noBreakHyphen":
            partes.append("-")
        elif nome == "txbxContent":
            partes.append("\n" + "\n".join(_blocos_docx(filho)) + "\n")
        # Fallback repete o que está em Choice.
        elif nome not in ("Fallback", "pPr", "rPr", "del", "instrText"):
            partes.append(_texto_docx(filho))
    return "".join(partes)


def _blocos_docx(elemento: ET.Element) -> Iterator[str]:
    for filho in elemento:
        nome = _nome(filho)
        if nome == "p":
            yield _texto_docx(filho)
        elif nome == "tr":
            celulas = [
                " ".join(_blocos_docx(c)) for c in filho.iter() if _nome(c) == "tc"
            ]
            yield "\t".join(celulas)
        else:
            yield from _blocos_docx(filho)


def _docx(pacote: zipfile.ZipFile) -> str:
    partes = [
        n
        for n in pacote.namelist()
        if re.fullmatch(r"word/(?:header|footer|footnotes|endnotes)\d*\.xml", n)
    ]
    ordem = [
        *sorted(n for n in partes if "header" in n),
        "word/document.xml",
        *sorted(n for n in partes if "header" not in n),
    ]
    blocos = ["\n".join(_blocos_docx(ET.fromstring(pacote.read(n)))) for n in ordem]
    return "\n\n".join(b for b in blocos if b.strip())


def _pptx(pacote: zipfile.ZipFile) -> str:
    slides = sorted(
        (
            n
            for n in pacote.namelist()
            if re.fullmatch(r"ppt/(?:slides|notesSlides)/\w+\d+\.xml", n)
        ),
        key=lambda n: (_numero(n), "notes" in n),
    )
    textos = []
    for nome in slides:
        paragrafos = [
            "".join(
                "\n" if _nome(t) == "br" else t.text or ""
                for t in p.iter()
                if _nome(t) in ("t", "br")
            )
            for p in ET.fromstring(pacote.read(nome)).iter()
            if _nome(p) == "p"
        ]
        textos.append("\n".join(paragrafos))
    return "\n\n".join(textos)


def _formatos(pacote: zipfile.ZipFile) -> list[str]:
    """Formato numérico de cada estilo de célula."""
    if "xl/styles.xml" not in pacote.namelist():
        return []
    raiz = ET.fromstring(pacote.read("xl/styles.xml"))
    proprios = {
        _atributo(f, "numFmtId"): _atributo(f, "formatCode")
        for f in raiz.iter()
        if _nome(f) == "numFmt"
    }
    datas = {str(n): "dd/mm/yyyy" for n in (*range(14, 18), 22)}
    estilos = next((e for e in raiz if _nome(e) == "cellXfs"), [])
    return [
        (proprios | datas).get(_atributo(x, "numFmtId"), "")
        for x in estilos
        if _nome(x) == "xf"
    ]


def _numero_formatado(valor: str, formato: str, base: datetime) -> str:
    try:
        numero = Decimal(valor)
    except InvalidOperation:
        return valor
    formato = formato.split(";")[0]
    limpo = re.sub(r'\[[^\]]*\]|"[^"]*"|\\.', "", formato).lower()
    if re.search(r"[dy]", limpo) and 0 < numero < 2958466:
        data = base + timedelta(days=float(numero))
        return f"{data:%d/%m/%Y %H:%M}" if "h" in limpo else f"{data:%d/%m/%Y}"
    # Máscara como 000\.000\.000\-00: é assim que CPF aparece em planilha.
    mascara = re.sub(r'\\(.)|"([^"]*)"', r"\1\2", formato)
    if numero == numero.to_integral_value() and numero >= 0:
        digitos = f"{numero:.0f}"
        zeros = mascara.count("0")
        if (
            zeros > 1
            and re.fullmatch(r"[0./() -]+", mascara)
            and not re.search(r"\.0+$", formato)
        ):
            digitos = digitos.zfill(zeros)
            sobra = len(digitos) - zeros
            fila = iter(digitos[sobra:])
            return digitos[:sobra] + "".join(
                next(fila) if c == "0" else c for c in mascara
            )
        return digitos
    return f"{numero:f}"


def _xlsx(pacote: zipfile.ZipFile) -> str:
    comuns = []
    if "xl/sharedStrings.xml" in pacote.namelist():
        for item in ET.fromstring(pacote.read("xl/sharedStrings.xml")):
            comuns.append("".join(t.text or "" for t in item.iter() if _nome(t) == "t"))
    formatos = _formatos(pacote)
    livro = ET.fromstring(pacote.read("xl/workbook.xml"))
    mil904 = any(_atributo(e, "date1904") in ("1", "true") for e in livro)
    base = datetime(1904, 1, 1) if mil904 else datetime(1899, 12, 30)
    alvos = {
        _atributo(r, "Id"): _atributo(r, "Target")
        for r in ET.fromstring(pacote.read("xl/_rels/workbook.xml.rels"))
    }
    textos = []
    for folha in livro.iter():
        if _nome(folha) != "sheet":
            continue
        alvo = alvos.get(_atributo(folha, "id"), "")
        caminho = alvo[1:] if alvo.startswith("/") else posixpath.join("xl", alvo)
        if "worksheets/" not in caminho:
            continue
        linhas = [_atributo(folha, "name")]
        for linha in ET.fromstring(pacote.read(caminho)).iter():
            if _nome(linha) != "row":
                continue
            celulas = [
                _celula(c, comuns, formatos, base) for c in linha if _nome(c) == "c"
            ]
            if any(celulas):
                linhas.append("\t".join(celulas).rstrip("\t"))
        textos.append("\n".join(linhas))
    return "\n\n".join(textos)


def _celula(
    celula: ET.Element, comuns: list[str], formatos: list[str], base: datetime
) -> str:
    tipo = celula.get("t", "n")
    if tipo == "inlineStr":
        return "".join(t.text or "" for t in celula.iter() if _nome(t) == "t")
    valor = next((v.text or "" for v in celula if _nome(v) == "v"), "")
    if tipo == "s" and valor:
        return comuns[int(valor)]
    if tipo != "n" or not valor:
        return valor
    estilo = int(celula.get("s", "0"))
    formato = formatos[estilo] if estilo < len(formatos) else ""
    return _numero_formatado(valor, formato, base)


def _texto_odf(elemento: ET.Element) -> str:
    partes = [elemento.text or ""]
    for filho in elemento:
        nome = _nome(filho)
        if nome == "s":
            partes.append(" " * int(_atributo(filho, "c") or 1))
        elif nome == "tab":
            partes.append("\t")
        elif nome == "line-break":
            partes.append("\n")
        elif nome in ("text-box", "note"):
            partes.append("\n" + "\n".join(_odf(filho)) + "\n")
        else:
            partes.append(_texto_odf(filho))
        partes.append(filho.tail or "")
    return "".join(partes)


def _odf(elemento: ET.Element) -> Iterator[str]:
    for filho in elemento:
        nome = _nome(filho)
        if nome in ("p", "h"):
            yield _texto_odf(filho)
        elif nome == "table-row":
            celulas = [
                " ".join(_odf(c))
                for c in filho
                if _nome(c) in ("table-cell", "covered-table-cell")
            ]
            if any(celulas):
                yield "\t".join(celulas).rstrip("\t")
        elif nome != "tracked-changes":
            yield from _odf(filho)


# --- HTML, e-mail e RTF ---


class _Html(HTMLParser):
    _BLOCOS = frozenset(
        [
            "p",
            "div",
            "br",
            "tr",
            "li",
            "h1",
            "h2",
            "h3",
            "h4",
            "h5",
            "h6",
            "table",
            "section",
            "article",
            "header",
            "footer",
            "blockquote",
            "pre",
            "dt",
            "dd",
            "title",
            "option",
        ]
    )

    def __init__(self) -> None:
        super().__init__()
        self.partes: list[str] = []
        self._mudo = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in ("script", "style"):
            self._mudo += 1
        elif tag in self._BLOCOS:
            self.partes.append("\n")
        elif tag in ("td", "th"):
            self.partes.append("\t")
        elif tag == "input":
            self.partes.append(f" {dict(attrs).get('value') or ''} ")

    def handle_endtag(self, tag: str) -> None:
        if tag in ("script", "style"):
            self._mudo = max(0, self._mudo - 1)
        elif tag in self._BLOCOS:
            self.partes.append("\n")

    def handle_data(self, data: str) -> None:
        if not self._mudo:
            self.partes.append(re.sub(r"\s+", " ", data))


def _html(texto: str) -> str:
    leitor = _Html()
    leitor.feed(texto)
    leitor.close()
    linhas = "".join(leitor.partes).split("\n")
    return re.sub(r"\n{3,}", "\n\n", "\n".join(x.strip() for x in linhas)).strip()


def _email(dados: bytes) -> tuple[str, list[str]]:
    mensagem = message_from_bytes(dados, policy=policy.default)
    nomes = {
        "From": "De",
        "To": "Para",
        "Cc": "Cc",
        "Date": "Data",
        "Subject": "Assunto",
    }
    linhas = [f"{pt}: {mensagem[en]}" for en, pt in nomes.items() if mensagem[en]]
    corpo = mensagem.get_body(preferencelist=("plain", "html"))
    texto = ""
    if corpo is not None:
        texto = str(corpo.get_content())
        if corpo.get_content_type() == "text/html":
            texto = _html(texto)
    anexos = any(True for _ in mensagem.iter_attachments())
    avisos = ["Os anexos do e-mail não foram lidos."] if anexos else []
    return "\n".join(linhas) + "\n\n" + texto, avisos


_RTF = re.compile(
    r"\\([a-z]{1,32})(-?\d{1,10})?[ ]?|\\'([0-9a-f]{2})|\\([^a-z])|([{}])|[\r\n]+|(.)",
    re.IGNORECASE,
)
_RTF_MUDO = frozenset(
    [
        "fonttbl",
        "colortbl",
        "stylesheet",
        "info",
        "pict",
        "object",
        "themedata",
        "datastore",
        "listtable",
        "listoverridetable",
        "rsidtbl",
        "generator",
        "latentstyles",
        "fldinst",
    ]
)
_RTF_ESPECIAL = {
    "par": "\n", "line": "\n", "row": "\n", "sect": "\n", "page": "\n",
    "tab": "\t", "cell": "\t", "emdash": "\u2014", "endash": "\u2013",
    "lquote": "\u2018", "rquote": "\u2019", "ldblquote": "\u201c",
    "rdblquote": "\u201d", "bullet": "\u2022",
}  # fmt: skip


def _rtf(dados: bytes) -> str:
    saida: list[str] = []
    pilha: list[tuple[bool, int]] = []
    mudo, reserva, pular = False, 1, 0
    for m in _RTF.finditer(dados.decode("latin-1")):
        palavra, numero, hexa, simbolo, chave, letra = m.groups()
        if chave == "{":
            pilha.append((mudo, reserva))
            pular = 0
        elif chave == "}":
            mudo, reserva = pilha.pop() if pilha else (False, 1)
            pular = 0
        elif palavra:
            if palavra in _RTF_MUDO:
                mudo = True
            elif palavra == "uc":
                reserva = int(numero or 1)
            elif palavra == "u" and numero:
                if not mudo:
                    saida.append(chr(int(numero) % 65536))
                pular = reserva
            elif palavra in _RTF_ESPECIAL and not mudo:
                saida.append(_RTF_ESPECIAL[palavra])
        elif simbolo == "*":
            mudo = True
        elif pular and (hexa or letra):
            pular -= 1
        elif not mudo:
            if hexa:
                saida.append(bytes([int(hexa, 16)]).decode("cp1252", "replace"))
            elif simbolo:
                saida.append({"~": " ", "_": "-", "-": ""}.get(simbolo, simbolo))
            elif letra:
                saida.append(letra)
    texto = "".join(saida)
    # Caracteres fora do plano básico vêm em dois pedaços.
    return texto.encode("utf-16", "surrogatepass").decode("utf-16", "replace")
