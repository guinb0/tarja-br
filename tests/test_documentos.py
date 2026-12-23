import time

import pytest

from tarja_br import OPCIONAIS, TIPOS, detectar
from tarja_br.digitos import certidao_valida, processo_valido, renavam_valido

CERTIDAO = "10453901552013100012021000012321"
CERTIDAO = CERTIDAO[:30] + next(
    f"{n:02}" for n in range(100) if certidao_valida(CERTIDAO[:30] + f"{n:02}")
)
CERTIDAO_COM_ESPACOS = " ".join(
    CERTIDAO[i:j]
    for i, j in (
        (0, 6),
        (6, 8),
        (8, 10),
        (10, 14),
        (14, 15),
        (15, 20),
        (20, 23),
        (23, 30),
        (30, 32),
    )
)
CHASSI = "9BWZZZ377VT004251"


def achados(texto, tipo):
    return [a.texto for a in detectar(texto, TIPOS) if a.tipo == tipo]


@pytest.mark.parametrize(
    ("texto", "tipo", "valor"),
    [
        ("RENAVAM nº 00891749063", "RENAVAM", "00891749063"),
        ("número do Renavam: 0089174906-3", "RENAVAM", "0089174906-3"),
        (f"chassi {CHASSI}, cor prata", "CHASSI", CHASSI),
        (f"chassi nº {CHASSI.lower()}", "CHASSI", CHASSI.lower()),
        (f"lote 12  {CHASSI}  FIAT/UNO", "CHASSI", CHASSI),
        ("Passaporte: FM123456", "PASSAPORTE", "FM123456"),
        ("passaporte brasileiro nº fm 123456", "PASSAPORTE", "fm 123456"),
        ("RNE V123456-7, chileno", "RNE", "V123456-7"),
        ("CRNM nº F1234567", "RNE", "F1234567"),
        (f"matrícula {CERTIDAO}", "CERTIDAO", CERTIDAO),
        (
            f"Certidão de nascimento {CERTIDAO_COM_ESPACOS}",
            "CERTIDAO",
            CERTIDAO_COM_ESPACOS,
        ),
        ("autos nº 0001234-13.2020.8.26.0100", "PROCESSO", "0001234-13.2020.8.26.0100"),
        (
            "autos nº 0001234-\n13.2020.8.26.0100",
            "PROCESSO",
            "0001234-\n13.2020.8.26.0100",
        ),
    ],
)
def test_encontra(texto, tipo, valor):
    assert achados(texto, tipo) == [valor]


@pytest.mark.parametrize(
    ("texto", "tipo"),
    [
        ("baixados no sistema RENAVAM. Processo 12345678901", "RENAVAM"),
        ("inutilização do chassi e das placas identificadas", "CHASSI"),
        ("código ABCDE12345FGHIJ67", "CHASSI"),
        ("o passaporte venceu em 2020", "PASSAPORTE"),
        ("passaporte da vacina, 12 doses", "PASSAPORTE"),
        ("pela RNE de 2019", "RNE"),
        ("número " + "1" * 32, "CERTIDAO"),
        ("processo 20260418", "PROCESSO"),
    ],
)
def test_ignora(texto, tipo):
    assert achados(texto, tipo) == []


def test_tabela_de_leilao():
    linha = f"99  ABC1D23   {CHASSI}  HONDA/CG 160   891749063  BA PRETA"
    assert [a.tipo for a in detectar(linha)] == ["PLACA", "CHASSI", "RENAVAM"]
    assert achados("inscrição 891749063", "RENAVAM") == []


def test_renavam_com_hifen_em_texto_com_placa():
    texto = "O carro tem 0089174906-3."
    assert achados(f"{texto}\nA placa é ABC1D23", "RENAVAM") == ["0089174906-3"]
    assert achados(texto, "RENAVAM") == []


def test_codigo_de_inscricao_nao_e_chassi_nem_renavam():
    assert achados("chassi e placa; inscrição EDC20SSA123456789", "CHASSI") == []
    assert achados("placa ABC1D23. Engenheira CREA 089174906-3", "RENAVAM") == []
    longe = "placa ABC1D23" + " texto" * 300
    assert achados(f"{longe} 0089174906-3", "RENAVAM") == []


def test_processo_so_quando_pedido():
    texto = "autos nº 0001234-13.2020.8.26.0100"
    assert OPCIONAIS == {"PROCESSO"}
    assert detectar(texto) == []
    assert [a.tipo for a in detectar(texto, ["PROCESSO"])] == ["PROCESSO"]


def test_digitos():
    assert renavam_valido("00891749063")
    assert renavam_valido("891749063")
    assert not renavam_valido("00891749064")
    assert not renavam_valido("00000000000")
    assert not certidao_valida(CERTIDAO[:-1] + str((int(CERTIDAO[-1]) + 1) % 10))
    assert not certidao_valida("1" * 31)
    assert processo_valido("00012341320208260100")
    assert not processo_valido("00012341420208260100")


@pytest.mark.parametrize(
    "trecho",
    ["renavam ", "chassi a", "9BWZZZ377VT00425", "ABC1D23 891749063 ", "passaporte ", "1234567-",
     "104539 01 ", "processo ", "9256e326-3588-", "id: ", "4111 1111 "],
)  # fmt: skip
def test_texto_hostil_nao_trava(trecho):
    inicio = time.process_time()
    detectar(trecho * (60_000 // len(trecho)))
    assert time.process_time() - inicio < 5
