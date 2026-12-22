import re
import subprocess
import sys
from pathlib import Path

from tarja_br import TIPOS

RAIZ = Path(__file__).parent.parent


def test_pacote_do_site_funciona_sozinho(tmp_path: Path) -> None:
    subprocess.run([sys.executable, RAIZ / "site" / "montar.py"], check=True)
    codigo = (
        "import sys; sys.path.insert(0, sys.argv[1]); import tarja_br;"
        "assert 'tarja_br.zip' in tarja_br.__file__;"
        "print(tarja_br.mascarar('CPF 529.982.247-25'))"
    )
    zip_ = RAIZ / "_site" / "tarja_br.zip"
    saida = subprocess.run(
        [sys.executable, "-S", "-c", codigo, zip_],
        capture_output=True,
        text=True,
        check=True,
        cwd=tmp_path,
    )
    assert saida.stdout.strip() == "CPF [CPF]"


def test_pagina_lista_todos_os_tipos() -> None:
    js = (RAIZ / "site" / "app.js").read_text(encoding="utf-8")
    bloco = js.split("const TIPOS = {")[1].split("};")[0]
    assert set(re.findall(r"^\s*(\w+):", bloco, re.MULTILINE)) == set(TIPOS)
