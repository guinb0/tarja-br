import time

import pytest

from tarja_br import TIPOS, detectar, mascarar


def achados(texto, **kw):
    return [(a.tipo, a.texto) for a in detectar(texto, **kw)]


@pytest.mark.parametrize(
    "texto, tipo, valor",
    [
        ("CPF 529.982.247-25.", "CPF", "529.982.247-25"),
        ("cpf: 52998224725", "CPF", "52998224725"),
        ("sou 529 982 247 25, obrigado", "CPF", "529 982 247 25"),
        ("CPF 529.982.247–25", "CPF", "529.982.247–25"),
        ("CPF 529.982.247-\n   25", "CPF", "529.982.247-\n   25"),
        ("empresa 11.222.333/0001-81", "CNPJ", "11.222.333/0001-81"),
        ("empresa 11222333000181", "CNPJ", "11222333000181"),
        ("CNPJ 12.ABC.345/01DE-35", "CNPJ", "12.ABC.345/01DE-35"),
        ("CNPJ 12ABC34501DE35", "CNPJ", "12ABC34501DE35"),
        ("minha CNH é 62472927637", "CNH", "62472927637"),
        ("PIS 120.56412.54-7", "PIS", "120.56412.54-7"),
        ("título de eleitor 1023 8501 0671", "TITULO_ELEITOR", "1023 8501 0671"),
        ("Cartão do SUS 898 0014 0000 0000", "CNS", "898 0014 0000 0000"),
        ("(11) 98765-4321", "TELEFONE", "(11) 98765-4321"),
        ("+55 11 98765-4321", "TELEFONE", "+55 11 98765-4321"),
        ("(61) 9 8765-4321", "TELEFONE", "(61) 9 8765-4321"),
        ("61 3333-4444", "TELEFONE", "61 3333-4444"),
        ("me chama no 11987654321", "TELEFONE", "11987654321"),
        ("sou 1023 8501 0671", "TITULO_ELEITOR", "1023 8501 0671"),
        ("me liga 98765-4321", "TELEFONE", "98765-4321"),
        ("whatsapp 11987654321", "TELEFONE", "11987654321"),
        ("ana.silva+x@exemplo.com.br.", "EMAIL", "ana.silva+x@exemplo.com.br"),
        ("joão@exemplo.com", "EMAIL", "joão@exemplo.com"),
        ("carro ABC1D23", "PLACA", "ABC1D23"),
        ("carro ABC-1234", "PLACA", "ABC-1234"),
        ("placa abc 1234", "PLACA", "abc 1234"),
        ("placa ISO-9001", "PLACA", "ISO-9001"),
        ("52998224725 (CPF)", "CPF", "52998224725"),
    ],
)
def test_encontra(texto, tipo, valor):
    assert achados(texto) == [(tipo, valor)]


@pytest.mark.parametrize(
    "tipo, valor",
    [
        ("CPF", "529-982-247-25"),
        ("CPF", "529. 982. 247-25"),
        ("CPF", "529,982,247-25"),
        ("CPF", "529.982.247 - 25"),
        ("CPF", "529.982.24725"),
        ("CPF", "5 2 9 9 8 2 2 4 7 2 5"),
        ("CNPJ", "11.222.333/0001.81"),
        ("CNPJ", "11.222.333 / 0001-81"),
        ("CNPJ", "11.222.333.0001-81"),
        ("PIS", "120.56412.54/5"),
        ("PIS", "12056412545"),
        ("CNS", "898-0014-0000-0000"),
        ("TITULO_ELEITOR", "10238501/0671"),
        ("TELEFONE", "11 987654321"),
        ("TELEFONE", "1198765-4321"),
        ("TELEFONE", "5511987654321"),
        ("TELEFONE", "0xx11 3333-4444"),
        ("TELEFONE", "11/98765-4321"),
        ("TELEFONE", "9 8765-4321"),
        ("TELEFONE", "11 98765 - 4321"),
        ("TELEFONE", "(11) 3333-4444"),
        ("TELEFONE", "(11) 98765- 4321"),
        ("EMAIL", "ana@ exemplo.com"),
        ("EMAIL", "ana(at)exemplo.com"),
        ("EMAIL", "ana arroba exemplo ponto com"),
        ("PLACA", "ABC 1D23"),
        ("PLACA", "ABC1234"),
    ],
)
def test_encontra_formato_baguncado_sem_rotulo(tipo, valor):
    assert achados(f"segue {valor}, ok") == [(tipo, valor)]


@pytest.mark.parametrize(
    "texto, tipo, valor",
    [
        ("CPF52998224725", "CPF", "52998224725"),
        ("CPF_529.982.247-25", "CPF", "529.982.247-25"),
        ("CPF 29.982.247-25", "CPF", "29.982.247-25"),
        (
            "cpf dele é o seguinte, anota aí por favor: 52998224726",
            "CPF",
            "52998224726",
        ),
        ("carro abc1d23", "PLACA", "abc1d23"),
        ("contate-nos pelo 1133334444", "TELEFONE", "1133334444"),
        ("deixou o 1133334444 para contato", "TELEFONE", "1133334444"),
    ],
)
def test_rotulo_colado_distante_ou_depois(texto, tipo, valor):
    assert achados(texto) == [(tipo, valor)]


def test_pedaco_de_documento_nao_vira_telefone():
    assert achados("me liga, o cartão é 898 0014 0000 0000") == [
        ("CNS", "898 0014 0000 0000")
    ]


def test_numero_anunciado_como_protocolo_nao_e_mascarado():
    assert achados("protocolo nº 12056412545") == []
    assert achados("protocolo 52998224725") == [("CPF", "52998224725")]


@pytest.mark.parametrize("entre", [" / ", "/", ", ", " e ", "; ", " ou "])
def test_lista_de_telefones_com_um_so_rotulo(entre):
    numeros = ["(11) 3333-4444", "3333-4445", "3333-4446"]
    assert achados(f"Fone: {entre.join(numeros)}. Edital 3333-4447") == [
        ("TELEFONE", n) for n in numeros
    ]


def test_numero_de_inscricao_nao_vira_pis():
    assert achados("inscrição 120 5641254-5") == []
    assert achados("PIS 120 5641254-5") == [("PIS", "120 5641254-5")]


@pytest.mark.parametrize(
    "texto, tipo, valor",
    [
        ("CNPJ nº 11.222.333\n/0001-81", "CNPJ", "11.222.333\n/0001-81"),
        ("CPF 529.982.247-2, para", "CPF", "529.982.247-2"),
        ("Tel: 1198765- 4321", "TELEFONE", "1198765- 4321"),
        ("(11) 3333-4444/2025", "TELEFONE", "(11) 3333-4444"),
        ("Cel: 8765-4321", "TELEFONE", "8765-4321"),
        ("(11) 3333-4444Fax", "TELEFONE", "(11) 3333-4444"),
        ("Fax: 3333-4444", "TELEFONE", "3333-4444"),
        ("(81) 3333. 4444 CT", "TELEFONE", "(81) 3333. 4444"),
        ("Fone: 3333.4444Email: x", "TELEFONE", "3333.4444"),
        ("DDD 74- 3333-4444", "TELEFONE", "74- 3333-4444"),
        ("74 - 3333-4444", "TELEFONE", "74 - 3333-4444"),
        ("CNPJ nº 11.222.333/0001-81Objeto: x", "CNPJ", "11.222.333/0001-81"),
        ("a@cidade.\n   sp.gov.br, e", "EMAIL", "a@cidade.\n   sp.gov.br"),
        ("a@exemplo.com.\nObrigado", "EMAIL", "a@exemplo.com"),
        ("(11) 8765-4321", "TELEFONE", "(11) 8765-4321"),
        ("Tel: 1198765 – 4321", "TELEFONE", "1198765 – 4321"),
        ("CNPJ: 11.222.333/0001-8, para", "CNPJ", "11.222.333/0001-8"),
    ],
)
def test_defeitos_comuns_de_documento_publicado(texto, tipo, valor):
    assert achados(texto) == [(tipo, valor)]


def test_telefone_sozinho_em_celula_de_tabela():
    linhas = ["Unidade     Horário    Telefone"]
    linhas += [f"UBS {i}       7h às 17h   3333-444{i}" for i in range(3)]
    linhas += ["Gestão      2019-2020", "ISSN 2345-6789"]
    assert achados("\n".join(linhas)) == [
        ("TELEFONE", f"3333-444{i}") for i in range(3)
    ]


def test_celular_antigo_ao_lado_de_outro_telefone():
    assert len(achados("(11) 8765-4321 / 9765-4321, código 8765-4322")) == 2


def test_coluna_de_telefone_sem_pontuacao():
    tabela = (
        "ESCOLA 1       CEP         TELEFONE       E-MAIL\n"
        "Escola A       41234567    32774444       a@exemplo.com\n"
        "Escola B       41234568    74-33334444\n"
        "Emitido em     20260131    20260131\n"
    )
    assert achados(tabela, tipos=["TELEFONE"]) == [
        ("TELEFONE", "32774444"),
        ("TELEFONE", "74-33334444"),
    ]


def test_coluna_de_telefone_acaba_com_a_tabela():
    tabela = "NOME       CEP       TELEFONE\n" + "texto\n" * 70
    assert achados(tabela + "                     32774444\n") == []


def test_dois_telefones_na_mesma_celula():
    linha = "UBS      3333-444{0} / 3333-555{0}    7h\nUPA   3333-666{0} 3333-777{0}\n"
    texto = "Telefone\n" + "".join(linha.format(i) for i in range(2))
    assert len(achados(texto)) == 8


def test_celulas_com_ddd_e_numero_colado():
    texto = "Telefone das escolas\n" + "".join(
        f"Escola {i}      74-3333444{i}     41234567\n" for i in range(3)
    )
    assert achados(texto) == [("TELEFONE", f"74-3333444{i}") for i in range(3)]
    longe = "Telefone na recepção. O processo foi aberto depois da vistoria feita. "
    assert achados(longe + "Auto de Fiscalização: 74-33334444") == []


def test_celula_isolada_nao_basta():
    assert (
        achados(
            "Telefone na recepção, dentro do horário normal de atendimento"
            " ao público, sem exceção\nCódigo     3333-4444\n"
        )
        == []
    )
    assert achados("a  3333-4444\nb  3333-4445\nc  3333-4446") == []


def test_celular_cortado_pela_tabela():
    assert achados("Posto A   (11) 98765      2345678\n") == [
        ("TELEFONE", "(11) 98765")
    ]
    assert achados("fale: (11) 98765-\n   4321") == [
        ("TELEFONE", "(11) 98765-\n   4321")
    ]


def test_numero_de_catalogo_em_nome_de_arquivo():
    assert achados("Parada (12056412545).jpg|thumb") == []
    assert achados("documento 52998224725.jpg") == [("CPF", "52998224725")]


def test_data_e_hora_so_vira_cnpj_com_rotulo():
    assert achados("arquivo 20140905052646") == []
    assert achados("CNPJ 20140905052646") == [("CNPJ", "20140905052646")]


def test_rotulo_nao_vale_para_o_numero_seguinte():
    texto = "CNPJ 11222333000181. O numero do protocolo e 88568106709072"
    assert achados(texto) == [("CNPJ", "11222333000181")]


def test_chave_de_nota_fiscal_nao_e_mascarada():
    chave = "3526 1023 8501 0671 0000 1550 0100 0000 1234 5678 9012"
    assert achados(chave) == []


@pytest.mark.parametrize(
    "texto",
    [
        "processo 0001234-56.2024.5.02.0001",
        "Processo SEI 00015-01009853/2026-01",
        "norma ISO-9001 e NBR-9050",
        "protocolo 2026123456789",
        "código 12345678901",
        "Lei 13.709/2018, de 14/08/2018",
        "valor de R$ 1.234.567,89",
        "período de 2019-2020 e ramal 1234",
        "use @fulano no twitter",
        "0800 722 1234",
        "processo SEI 1234 e galáxia NGC 4567",
        "norma NBR9050, REF1234",
        "tabela 12 2024 2025",
        "disputou a liga na temporada 2025–2026",
        "a liga de 2025 2026",
        "em 31 2019-2020 e 31 - 2019-2020",
        "temporada 2019-2020 e 2021-2022, ISSN 2345-6789",
        "processo 91127-99315311/2026-30",
        "código 535289995275548",
    ],
)
def test_ignora(texto):
    assert achados(texto) == []


def test_cpf_digitado_errado_ainda_e_dado_pessoal():
    [a] = detectar("CPF 529.982.247-26")
    assert (a.tipo, a.valido) == ("CPF", False)


def test_contexto_mais_proximo_decide_numeros_de_onze_digitos():
    assert achados("CPF 52998224725, PIS 12056412547, CNH 62472927637") == [
        ("CPF", "52998224725"),
        ("PIS", "12056412547"),
        ("CNH", "62472927637"),
    ]


def test_posicoes_batem_com_o_texto_original():
    texto = "Ação №1 — São João: CPF\u00a0529.982.247‑25 e ana@exemplo.com"
    encontrados = detectar(texto)
    assert [a.tipo for a in encontrados] == ["CPF", "EMAIL"]
    assert all(texto[a.inicio : a.fim] == a.texto for a in encontrados)


def test_mascarar():
    texto = "CPF 529.982.247-25, tel (11) 98765-4321"
    assert mascarar(texto) == "CPF [CPF], tel [TELEFONE]"
    assert mascarar(texto, tipos=["TELEFONE"]).startswith("CPF 529.982.247-25")
    assert mascarar(texto, estilo="tarja") == f"CPF {'█' * 14}, tel {'█' * 15}"
    assert mascarar(texto, estilo=lambda a: a.texto[-2:]) == "CPF 25, tel 21"
    assert mascarar("nada aqui") == "nada aqui"


def test_filtro_nao_reclassifica():
    assert achados("CPF 52998224725", tipos=["TELEFONE"]) == []


def test_argumentos_invalidos():
    with pytest.raises(ValueError, match="Tipos desconhecidos"):
        detectar("x", tipos=["NOME"])
    with pytest.raises(ValueError, match="Estilo desconhecido"):
        mascarar("x", estilo="outro")
    assert "CPF" in TIPOS


def test_planilha_grande():
    linhas = "CPF 529.982.247-25;ana@exemplo.com\n" * 5000
    inicio = time.process_time()
    assert len(detectar(linhas)) == 10_000
    assert time.process_time() - inicio < 10


@pytest.mark.parametrize("trecho", ["a.", "1", "1 ", "a@a.", "9-", "1.", "ABC1"])
def test_texto_hostil_nao_trava(trecho):
    inicio = time.process_time()
    detectar(trecho * (100_000 // len(trecho)))
    assert time.process_time() - inicio < 5
