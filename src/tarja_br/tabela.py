"""Telefones em tabelas alinhadas por espaços, como as extraídas de PDF."""

import re
from collections.abc import Iterator

from .detectores import TELEFONE_EM_COLUNA

_CELULA = re.compile(r"\S+(?: \S+)*")
_TITULO = re.compile(r"(?:tele)?fones?\b|celular|whatsapp", re.IGNORECASE)
_MAIOR_TITULO = 30
_MINIMO_DE_COLUNAS = 3
_MAXIMO_DE_DIGITOS = 3
_FOLGA = 14
# A tabela acabou se a coluna fica este tanto de linhas sem telefone.
_LINHAS_SEM_TELEFONE = 60


def _colunas(linha: str) -> list[tuple[int, int, bool]]:
    """Colunas de um cabeçalho com telefone; vazio se a linha não for um."""
    if not _TITULO.search(linha):
        return []
    colunas = [
        (m.start(), m.end(), len(m[0]) <= _MAIOR_TITULO and bool(_TITULO.match(m[0])))
        for m in _CELULA.finditer(linha)
    ]
    if len(colunas) < _MINIMO_DE_COLUNAS or not any(c[2] for c in colunas):
        return []
    return [] if sum(c.isdigit() for c in linha) > _MAXIMO_DE_DIGITOS else colunas


def telefones_em_coluna(texto: str) -> Iterator[tuple[int, int]]:
    """Posições dos números que ficam embaixo de um cabeçalho "Telefone"."""
    colunas: list[tuple[int, int, bool]] = []
    base = sem_telefone = 0
    for linha in texto.splitlines(keepends=True):
        if novas := _colunas(linha):
            colunas, sem_telefone = novas, 0
        elif colunas:
            sem_telefone += 1
            for m in TELEFONE_EM_COLUNA.finditer(linha):
                inicio, fim = m.span()
                distancia, outra_coluna = min(
                    (max(c[0] - fim, inicio - c[1], 0), not c[2]) for c in colunas
                )
                if distancia <= _FOLGA and not outra_coluna:
                    sem_telefone = 0
                    yield base + inicio, base + fim
            if sem_telefone > _LINHAS_SEM_TELEFONE:
                colunas = []
        base += len(linha)
