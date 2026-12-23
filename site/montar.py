"""Monta o site em _site/, com a biblioteca dentro. Uso: python site/montar.py"""

import shutil
import zipfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
DESTINO = RAIZ / "_site"


def montar(destino: Path = DESTINO) -> None:
    destino.mkdir(exist_ok=True)
    for nome in ("index.html", "estilo.css", "app.js", "arquivos.js", "icone.svg"):
        shutil.copy(RAIZ / "site" / nome, destino)
    with zipfile.ZipFile(destino / "tarja_br.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for arquivo in sorted((RAIZ / "src" / "tarja_br").glob("*.py")):
            z.write(arquivo, f"tarja_br/{arquivo.name}")
        z.write(RAIZ / "site" / "leitura.py", "leitura.py")


if __name__ == "__main__":
    montar()
