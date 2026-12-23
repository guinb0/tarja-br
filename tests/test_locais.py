import time

import pytest

from tarja_br import detectar, mascarar
from tarja_br.digitos import luhn_valido


def achados(texto, tipo):
    return [a.texto for a in detectar(texto) if a.tipo == tipo]


@pytest.mark.parametrize(
    ("texto", "endereco"),
    [
        ("Mora na Rua das Flores, 123.", "Rua das Flores, 123"),
        ("Avenida dos Ipês 1121, Goiânia", "Avenida dos Ipês 1121"),
        ("sede: Av. Paulista, nº 1.578 - São Paulo", "Av. Paulista, nº 1.578"),
        ("na Rua São Carlos, n.º 999 - em nome", "Rua São Carlos, n.º 999"),
        ("R. Chico Mendes, n. 1842 - Centro", "R. Chico Mendes, n. 1842 - Centro"),
        ("RUA NOVE DE MAIO - SN", "RUA NOVE DE MAIO - SN"),
        ("Praça Castelo Branco, s/nº, Niterói", "Praça Castelo Branco, s/nº"),
        ("Rodovia Chico Mendes, km 12", "Rodovia Chico Mendes, km 12"),
        (
            "Avenida Jorge Amado, Quadra H, Lote 9",
            "Avenida Jorge Amado, Quadra H, Lote 9",
        ),
        (
            "Rua Bahia, 20, apto 31, bloco B - Jardim das Flores, Recife",
            "Rua Bahia, 20, apto 31, bloco B - Jardim das Flores",
        ),
        ("rua duque de caxias, n. 216, casa 2", "rua duque de caxias, n. 216, casa 2"),
        ("residente na Rua Limoges, no Parque", "Rua Limoges"),
        ("Rua Barão do\nRio Branco, 45", "Rua Barão do\nRio Branco, 45"),
        (
            "Rua Dom Pedro, 12 - Bairro Centro Telefone: 1",
            "Rua Dom Pedro, 12 - Bairro Centro",
        ),
    ],
)
def test_endereco(texto, endereco):
    assert achados(texto, "ENDERECO") == [endereco]


@pytest.mark.parametrize(
    "texto",
    [
        "Moro na rua há 3 anos.",
        "Blocos de rua em 2019.",
        "A Rua Augusta é famosa.",
        "início na Rua Direita, 15 de março de 2020",
        "Voltou à TV Cultura. Em 1995, saiu.",
        "R. Souza, 2010.",
        "A avenida tem 40 metros.",
        "Avenida Tancredo Neves (99) 3333-4444",
    ],
)
def test_nao_e_endereco(texto):
    assert achados(texto, "ENDERECO") == []


@pytest.mark.parametrize(
    ("texto", "cep"),
    [
        ("São Paulo, 01310-100", "01310-100"),
        ("CEP: 01.310-100", "01.310-100"),
        ("CEP 01310100", "01310100"),
        ("o cep daqui é 37279099 né", "37279099"),
        ("Rua das Flores 12, 97790994, em razão", "97790994"),
    ],
)
def test_cep(texto, cep):
    assert achados(texto, "CEP") == [cep]


@pytest.mark.parametrize(
    "texto", ["protocolo 01310100", "peça 01310-1005", "CEP e telefone 33334444"]
)
def test_nao_e_cep(texto):
    assert achados(texto, "CEP") == []


@pytest.mark.parametrize(
    ("texto", "contas"),
    [
        ("Agência nº 1234-x, conta corrente nº 12345-6", ["1234-x", "12345-6"]),
        ("Ag: 4832 / CC: 679168-3", ["4832", "679168-3"]),
        ("ag. 9093-6 c/c 31.062-2", ["9093-6", "31.062-2"]),
        ("a agência é 2849 e a conta é a 415120", ["2849", "415120"]),
        ("Ag/Conta: 1234/56789-0", ["1234/56789-0"]),
    ],
)
def test_conta_bancaria(texto, contas):
    assert achados(texto, "CONTA_BANCARIA") == contas


@pytest.mark.parametrize(
    "texto",
    [
        "a conta de luz de 2019",
        "conta: 2.350,00",
        "a conta com 15000 habitantes",
        "art. 5 do CC 10406",
        "por conta das 12345 pessoas",
    ],
)
def test_nao_e_conta_bancaria(texto):
    assert achados(texto, "CONTA_BANCARIA") == []


def test_chave_pix_aleatoria():
    chave = "9256e326-3588-4210-98a1-40f55be613f8"
    assert achados(f"Faz um Pix na chave {chave}", "CHAVE_PIX") == [chave]
    assert achados(f"Me manda aqui: {chave} pra facilitar", "CHAVE_PIX") == [chave]
    assert achados(f"FORMA DE PAGAMENTO: {chave}.", "CHAVE_PIX") == [chave]
    for codigo in (
        "request_id: ",
        "Backup falhou. Job ",
        '"id": "',
        "arquivo ",
        "https://exemplo.com/?a=1#x-",
    ):
        assert achados(codigo + chave, "CHAVE_PIX") == []
    assert achados(f"pix em https://exemplo.com/{chave}", "CHAVE_PIX") == []


@pytest.mark.parametrize(
    "numero", ["4111 1111 1111 1111", "5555-5555-5555-4444", "3782 822463 10005"]
)
def test_cartao(numero):
    [achado] = detectar(f"pago com {numero} ontem")
    assert (achado.tipo, achado.texto, achado.valido) == ("CARTAO", numero, True)


def test_cartao_so_com_rotulo():
    assert achados("cartão de crédito 4111111111111111", "CARTAO") == [
        "4111111111111111"
    ]
    assert achados("cartão 4111 1111 1111 1112", "CARTAO") == ["4111 1111 1111 1112"]
    assert achados("lote 4111111111111111", "CARTAO") == []
    for texto in (
        "protocolo nº 4111 1111 1111 1112",
        "anos 2019 2020 2021 2022",
        "1234 4111 1111 1111 1112",
        "4111 1111 1111 1112 1234 5678",
        "ligue 3333 4444 3333 5555",
    ):
        assert achados(texto, "CARTAO") == []


def test_cartao_com_digito_errado_ainda_e_mascarado():
    [achado] = detectar("mandei o número 4111 1111 1111 1112 pra ela")
    assert (achado.tipo, achado.valido) == ("CARTAO", False)


def test_luhn():
    assert luhn_valido("4111111111111111")
    assert not luhn_valido("4111111111111112")
    assert not luhn_valido("0000000000000000")


def test_mascarar_ficha():
    ficha = "Rua Bahia, 20, CEP 40170-110, fone (71) 98765-4321, ag. 1234 conta 56789-0"
    assert mascarar(ficha) == (
        "[ENDERECO], CEP [CEP], fone [TELEFONE], ag. [CONTA_BANCARIA] conta [CONTA_BANCARIA]"
    )


@pytest.mark.parametrize(
    "trecho",
    ["Rua A ", "rua a ", "Av. ", "Rua das ", "Rua A, ", "endereço rua ", "conta ", "agencia nº ",
     "cep ", "cartao ", "1111 ", "Rua A, 1, casa 2, ", "Rua\n", "residente na Rua Bela "],
)  # fmt: skip
def test_texto_hostil_nao_trava(trecho):
    inicio = time.process_time()
    detectar(trecho * (60_000 // len(trecho)))
    assert time.process_time() - inicio < 5


@pytest.mark.parametrize(
    ("texto", "tipo", "valor"),
    [
        ("Brasília/DF, CEP 70000-\n123, sala 2", "CEP", "70000-\n123"),
        ("CEP: 70.000-\n123", "CEP", "70.000-\n123"),
        ("fones: 3333-4444/4445.", "TELEFONE", "3333-4444/4445"),
        ("tel. (61) 3333-4444/4445", "TELEFONE", "(61) 3333-4444/4445"),
        ("CPF sob o nº 529.982.247,25", "CPF", "529.982.247,25"),
        ("CPF/CNPJ n° 529.982.247\n25", "CPF", "529.982.247\n25"),
        ("CNPJ: 11.222.333/00001-81", "CNPJ", "11.222.333/00001-81"),
        ("CNPJ nº 11.222.333/001-81", "CNPJ", "11.222.333/001-81"),
        ("CPF sob o nº 5299822472, sócio", "CPF", "5299822472"),
        (
            "à Rua Monsenhor Mar- ques nº 12 e",
            "ENDERECO",
            "Rua Monsenhor Mar- ques nº 12",
        ),
        (
            "Avenida Cesário de Melo, N.345",
            "ENDERECO",
            "Avenida Cesário de Melo, N.345",
        ),
        ("sua conta corrente de nº 1.234-5 mantida", "CONTA_BANCARIA", "1.234-5"),
        ("Fone: 211-1234 ZONA LESTE", "TELEFONE", "211-1234"),
        ("Telefax: (031) 211-1234", "TELEFONE", "(031) 211-1234"),
    ],
)
def test_defeitos_vistos_em_diarios(texto, tipo, valor):
    assert achados(texto, tipo) == [valor]


def test_numero_em_link_nao_e_documento():
    assert detectar("https://zoom.us/j/12056412870?pwd=x") == []
    assert achados("PIS 12056412870", "PIS") == ["12056412870"]


def test_numero_da_junta_e_de_referencia_sao_neutros():
    assert detectar("NIRE: 12056412870") == []
    assert detectar("Nº de Referência: 12056412870") == []
