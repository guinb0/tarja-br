"""Dígitos verificadores. As funções recebem o valor já sem pontuação."""

from collections.abc import Iterable


def _soma(valores: Iterable[int], pesos: Iterable[int]) -> int:
    return sum(v * p for v, p in zip(valores, pesos, strict=False))


def _so_digitos(valor: str, tamanho: int) -> bool:
    return len(valor) == tamanho and valor.isascii() and valor.isdigit()


def _dv_mod11(soma: int) -> int:
    resto = soma % 11
    return 0 if resto < 2 else 11 - resto


def cpf_valido(valor: str) -> bool:
    if not _so_digitos(valor, 11) or len(set(valor)) == 1:
        return False
    d = [int(c) for c in valor]
    return d[9] == _dv_mod11(_soma(d[:9], range(10, 1, -1))) and d[10] == _dv_mod11(
        _soma(d[:10], range(11, 1, -1))
    )


def cnpj_valido(valor: str) -> bool:
    """Aceita o CNPJ numérico e o alfanumérico (IN RFB 2.229/2024)."""
    if len(valor) != 14 or not valor.isascii() or not valor.isalnum():
        return False
    if valor != valor.upper() or not valor[12:].isdigit() or len(set(valor)) == 1:
        return False
    d = [ord(c) - 48 for c in valor]
    pesos = (6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2)
    return d[12] == _dv_mod11(_soma(d[:12], pesos[1:])) and d[13] == _dv_mod11(
        _soma(d[:13], pesos)
    )


def cnh_valida(valor: str) -> bool:
    if not _so_digitos(valor, 11) or len(set(valor)) == 1:
        return False
    d = [int(c) for c in valor]
    primeiro = _soma(d[:9], range(9, 0, -1)) % 11
    desconto = 0
    if primeiro == 10:
        primeiro, desconto = 0, 2
    segundo = _soma(d[:9], range(1, 10)) % 11 - desconto
    if segundo < 0:
        segundo += 11
    if segundo == 10:
        segundo = 0
    return d[9] == primeiro and d[10] == segundo


def pis_valido(valor: str) -> bool:
    if not _so_digitos(valor, 11) or len(set(valor)) == 1:
        return False
    d = [int(c) for c in valor]
    return d[10] == _dv_mod11(_soma(d[:10], (3, 2, 9, 8, 7, 6, 5, 4, 3, 2)))


def titulo_valido(valor: str) -> bool:
    if not _so_digitos(valor, 12) or not 1 <= int(valor[8:10]) <= 28:
        return False
    d = [int(c) for c in valor]
    sp_ou_mg = valor[8:10] in ("01", "02")

    def dv(soma: int) -> int:
        resto = soma % 11
        if resto == 0 and sp_ou_mg:
            return 1
        return 0 if resto == 10 else resto

    return d[10] == dv(_soma(d[:8], range(2, 10))) and d[11] == dv(
        _soma(d[8:11], (7, 8, 9))
    )


def cns_valido(valor: str) -> bool:
    if not _so_digitos(valor, 15) or valor[0] not in "12789":
        return False
    return _soma((int(c) for c in valor), range(15, 0, -1)) % 11 == 0


def luhn_valido(valor: str) -> bool:
    """Cartão de crédito e débito."""
    if not valor.isascii() or not valor.isdigit() or len(set(valor)) == 1:
        return False
    d = [int(c) for c in reversed(valor)]
    return (sum(d[::2]) + sum(sum(divmod(2 * n, 10)) for n in d[1::2])) % 10 == 0


def renavam_valido(valor: str) -> bool:
    """Aceita também os antigos, de 9 dígitos, sem os zeros à esquerda."""
    if not 9 <= len(valor) <= 11 or not valor.isascii() or not valor.isdigit():
        return False
    if len(set(valor)) == 1:
        return False
    d = [int(c) for c in valor.zfill(11)]
    return d[10] == _soma(d[:10], (3, 2, 9, 8, 7, 6, 5, 4, 3, 2)) * 10 % 11 % 10


def certidao_valida(valor: str) -> bool:
    """Matrícula das certidões de nascimento, casamento e óbito."""
    if not _so_digitos(valor, 32) or len(set(valor)) == 1:
        return False
    d = [int(c) for c in valor]
    pesos = [(2 + i) % 11 for i in range(30)]
    primeiro = min(_soma(d[:30], pesos) % 11, 10)
    primeiro = 1 if primeiro == 10 else primeiro
    segundo = _soma(d[:31], [1, *pesos]) % 11
    return d[30] == primeiro and d[31] == (1 if segundo == 10 else segundo)


def processo_valido(valor: str) -> bool:
    """Numeração única do CNJ (Resolução 65/2008), módulo 97."""
    if not _so_digitos(valor, 20):
        return False
    return int(valor[:7] + valor[9:] + valor[7:9]) % 97 == 1
