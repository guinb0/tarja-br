import importlib.util
import io
import zipfile
from pathlib import Path

import pytest

_ORIGEM = Path(__file__).parent.parent / "site" / "leitura.py"
_spec = importlib.util.spec_from_file_location("leitura", _ORIGEM)
assert _spec and _spec.loader
leitura = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(leitura)


def pacote(**arquivos: str) -> bytes:
    memoria = io.BytesIO()
    with zipfile.ZipFile(memoria, "w") as z:
        for nome, conteudo in arquivos.items():
            z.writestr(nome.replace("__", "/").replace("_X", ".xml"), conteudo)
    return memoria.getvalue()


W = 'xmlns:w="w" xmlns:mc="mc"'


def test_docx() -> None:
    corpo = f"""<w:document {W}><w:body>
      <w:p><w:r><w:t>CPF 529.982</w:t></w:r><w:r><w:t>.247-25</w:t></w:r></w:p>
      <w:tbl><w:tr><w:tc><w:p><w:r><w:t>RG</w:t></w:r></w:p></w:tc>
      <w:tc><w:p><w:r><w:t>12.345.678-9</w:t></w:r></w:p></w:tc></w:tr></w:tbl>
      <w:p><w:r><mc:AlternateContent><mc:Choice><w:txbxContent><w:p><w:r><w:t>caixa</w:t>
      </w:r></w:p></w:txbxContent></mc:Choice><mc:Fallback><w:t>caixa</w:t></mc:Fallback>
      </mc:AlternateContent></w:r></w:p>
      <w:p><w:del><w:r><w:delText>apagado</w:delText></w:r></w:del></w:p>
      </w:body></w:document>"""
    topo = f"<w:hdr {W}><w:p><w:r><w:t>Cabeçalho</w:t></w:r></w:p></w:hdr>"
    texto, avisos = leitura.ler(
        pacote(word__document_X=corpo, word__header1_X=topo, word__media__a="x")
    )
    assert texto.startswith("Cabeçalho\n\nCPF 529.982.247-25\nRG\t12.345.678-9\n")
    assert texto.count("caixa") == 1
    assert "apagado" not in texto
    assert avisos


def test_xlsx_com_data_e_cpf_numerico() -> None:
    texto, avisos = leitura.ler(
        pacote(
            xl__workbook_X='<w xmlns:r="r"><sheets><sheet name="Gente" r:id="a"/></sheets></w>',
            **{
                "xl/_rels/workbook.xml.rels": '<R><r Id="a" Target="worksheets/s1.xml"/></R>'
            },
            xl__sharedStrings_X="<s><si><t>CPF</t></si><si><r><t>Nas</t></r><r><t>cimento</t></r></si></s>",
            xl__styles_X=r"""<s><numFmts><numFmt numFmtId="170" formatCode="000\.000\.000\-00"/>
              </numFmts><cellXfs><xf numFmtId="0"/><xf numFmtId="14"/><xf numFmtId="170"/></cellXfs></s>""",
            xl__worksheets__s1_X="""<w><sheetData><row><c t="s"><v>0</v></c><c t="s"><v>1</v></c></row>
              <row><c s="2"><v>1234567890</v></c><c s="1"><v>31841</v></c><c><v>5.2998224725E10</v></c>
              <c><v>1.5</v></c></row></sheetData></w>""",
        )
    )
    assert texto.splitlines() == [
        "Gente",
        "CPF\tNascimento",
        "012.345.678-90\t05/03/1987\t52998224725\t1.5",
    ]
    assert not avisos


def test_pptx_em_ordem() -> None:
    slides = {
        f"ppt/slides/slide{n}.xml": f"<s><p><r><t>slide {n}</t></r></p></s>"
        for n in (10, 2)
    }
    texto, _ = leitura.ler(pacote(ppt__presentation_X="<p/>", **slides))
    assert texto == "slide 2\n\nslide 10"


def test_odt() -> None:
    corpo = """<d xmlns:t="t" xmlns:b="b"><t:p>CPF<t:s t:c="2"/>529<t:span>.982</t:span>.247-25</t:p>
      <b:table-row><b:table-cell><t:p>RG</t:p></b:table-cell><b:table-cell><t:p>1</t:p>
      </b:table-cell></b:table-row></d>"""
    assert leitura.ler(pacote(content_X=corpo))[0] == "CPF  529.982.247-25\nRG\t1"


def test_rtf() -> None:
    rtf = rb"{\rtf1\ansi{\fonttbl{\f0 Arial;}}{\*\generator x;}Jo\'e3o \b CPF\b0  529\par fim \u8364?}"
    assert leitura.ler(rtf) == ("João CPF 529\nfim €", [])


def test_html_e_email() -> None:
    html = "<html><style>a{}</style><p>CPF&nbsp;<b>529</b></p><p>fim<script>x</script>"
    assert leitura.ler(html.encode())[0].split() == ["CPF", "529", "fim"]
    eml = (
        "From: ana@exemplo.com\nTo: b@exemplo.com\nSubject: =?utf-8?q?ol=C3=A1?=\n"
        "MIME-Version: 1.0\nContent-Type: text/plain; charset=utf-8\n"
        "Content-Transfer-Encoding: quoted-printable\n\nCPF 529=2E982\n"
    )
    texto, _ = leitura.ler(eml.encode())
    assert "De: ana@exemplo.com" in texto
    assert "Assunto: olá" in texto
    assert "CPF 529.982" in texto


@pytest.mark.parametrize("codificacao", ["utf-8", "cp1252", "utf-16"])
def test_texto_em_varias_codificacoes(codificacao: str) -> None:
    assert leitura.ler("ação".encode(codificacao))[0] == "ação"


@pytest.mark.parametrize(
    "dados",
    [
        b"\xd0\xcf\x11\xe0 antigo",
        b"MZ\0\0binario",
        b"PK\x03\x04quebrado",
        pacote(qualquer="x"),
        pacote(word__document_X="<quebrado"),
    ],
)
def test_recusa_com_explicacao(dados: bytes) -> None:
    with pytest.raises(leitura.NaoSuportado, match="."):
        leitura.ler(dados)


def test_recusa_arquivo_que_expande_demais(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(leitura, "MAXIMO_ABERTO", 10)
    with pytest.raises(leitura.NaoSuportado, match="grande"):
        leitura.ler(pacote(word__document_X="x" * 11))
