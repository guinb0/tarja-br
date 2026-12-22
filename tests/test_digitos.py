import random

import pytest
import validate_docbr as docbr

from tarja_br import digitos

PARES = [
    (digitos.cpf_valido, docbr.CPF(), 11),
    (digitos.cnpj_valido, docbr.CNPJ(), 14),
    (digitos.cnh_valida, docbr.CNH(), 11),
    (digitos.pis_valido, docbr.PIS(), 11),
    (digitos.titulo_valido, docbr.TituloEleitoral(), 12),
    (digitos.cns_valido, docbr.CNS(), 15),
]


def titulo_de_sp_ou_mg(valor):
    """A validate-docbr não aplica a regra especial dessas duas UFs."""
    return len(valor) == 12 and valor[8:10] in ("01", "02")


def test_titulo_de_sp_e_mg_troca_resto_zero_por_um():
    assert digitos.titulo_valido("336315670281")
    assert not digitos.titulo_valido("336315670280")


@pytest.mark.parametrize("nosso, oraculo, tamanho", PARES)
def test_aceita_o_que_a_validate_docbr_gera(nosso, oraculo, tamanho):
    for _ in range(500):
        valor = oraculo.generate()
        assert nosso(valor) or titulo_de_sp_ou_mg(valor), valor


@pytest.mark.parametrize("nosso, oraculo, tamanho", PARES)
def test_concorda_com_a_validate_docbr_em_numeros_quase_certos(nosso, oraculo, tamanho):
    sorteio = random.Random(42)
    for _ in range(500):
        valor = list(oraculo.generate())
        valor[sorteio.randrange(tamanho)] = str(sorteio.randrange(10))
        valor = "".join(valor)
        if not titulo_de_sp_ou_mg(valor):
            assert nosso(valor) == oraculo.validate(valor), valor


def test_cnpj_alfanumerico_do_exemplo_da_receita():
    assert digitos.cnpj_valido("12ABC34501DE35")
    assert not digitos.cnpj_valido("12ABC34501DE36")
    assert not digitos.cnpj_valido("12abc34501de35")


@pytest.mark.parametrize("nosso, _, tamanho", PARES)
def test_recusa_tamanho_errado_e_algarismo_de_outro_alfabeto(nosso, _, tamanho):
    assert not nosso("")
    assert not nosso("1" * (tamanho - 1))
    assert not nosso("²" * tamanho)
    assert not nosso("٣" * tamanho)
