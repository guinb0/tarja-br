import pytest

from tarja_br import detectar


def achados(texto):
    return [(a.tipo, a.texto) for a in detectar(texto)]


@pytest.mark.parametrize(
    "texto, valor",
    [
        ("RG 12.345.678-9", "12.345.678-9"),
        ("RG nº 12.345.678-X SSP/SP", "12.345.678-X"),
        ("RG: 123456789, casado", "123456789"),
        ("R.G.: 1.234.567 SSP/DF", "1.234.567"),
        ("rg MG-12.345.678", "MG-12.345.678"),
        ("RG MG 12.345.678", "MG 12.345.678"),
        ("RG12345678", "12345678"),
        ("RG 12.345.678-9SSP/SP", "12.345.678-9"),
        ("meu rg é 12 345 678 9", "12 345 678 9"),
        ("cédula de identidade nº 1234567-8", "1234567-8"),
        ("carteira de identidade RG n.º 12.345.678-9", "12.345.678-9"),
        ("Registro Geral 1234567890", "1234567890"),
        ("rg=12.345.678-9", "12.345.678-9"),
        ("esqueci meu rg em casa, o numero é 1.234.567", "1.234.567"),
        ("RG nº 0123456789012 SSP/CE", "0123456789012"),
    ],
)
def test_rg(texto, valor):
    assert achados(texto) == [("RG", valor)]


def test_rg_e_cpf_juntos():
    assert achados("RG e CPF: 12.345.678-9 e 529.982.247-25") == [
        ("RG", "12.345.678-9"),
        ("CPF", "529.982.247-25"),
    ]
    assert achados("CPF/RG: 52998224725") == [("CPF", "52998224725")]
    assert achados("RG/CPF 529.982.247-26") == [("CPF", "529.982.247-26")]


@pytest.mark.parametrize(
    "texto, valor",
    [
        ("Data de nascimento: 05/11/1987", "05/11/1987"),
        ("DATA DE NASCIMENTO 05.11.1987", "05.11.1987"),
        ("Dt. Nasc.: 5/11/87", "5/11/87"),
        ("nasc. 05/11/1987", "05/11/1987"),
        ("DN: 05/11/1987", "05/11/1987"),
        ("D.N.: 05111987", "05111987"),
        ("CPF nada; Nascimento: 05/11/1987", "05/11/1987"),
        ("divorciado, nascimento 05-11-1987", "05-11-1987"),
        ("solteiro e nascimento 5 de março de 1987.", "5 de março de 1987"),
        ("solteiro e nascimento 05/11/1987.", "05/11/1987"),
        ("Ela nasceu em 05/11/1987", "05/11/1987"),
        ("anote: Nascimento = 05/11/1987", "05/11/1987"),
        ("Nascimento do titular informado: 05/11/1987", "05/11/1987"),
        ('{"nascimento":"05/11/1987"}', "05/11/1987"),
        ("birth_date=1987-11-05", "1987-11-05"),
        ("nascida em 5 de março de 1987", "5 de março de 1987"),
        ("nascido(a) aos 1º de maio de 1987", "1º de maio de 1987"),
        ("nascido em São Paulo, no dia 05/11/1987", "05/11/1987"),
        ("nasci dia 05/11/1987", "05/11/1987"),
        ("data de nascimento 1987-11-05", "1987-11-05"),
    ],
)
def test_data_de_nascimento(texto, valor):
    assert achados(texto) == [("DATA_NASCIMENTO", valor)]


@pytest.mark.parametrize(
    "texto",
    [
        "João Nascimento 01/02/2024",
        "Maria do Nascimento Silva 01/02/2024",
        "Ana Nascimento: 01/02/2024",
        "reunião em 01/02/2024",
        "Souza, Nascimento 01/02/2024",
        "os nascidos em ou após 1º de janeiro de 2005",
        "nascidos entre 01/01/1990 e 31/12/1999",
        "nascimento de uma ideia em 2024",
        "data de nascimento: 45/13/1987",
        "identidade visual 12345678",
        "a org 12345678 publicou",
        "RG não informado. Valor 12.345.678",
        "Portaria RG 2024",
        "identidade: 2024-05-10",
    ],
)
def test_ignora(texto):
    assert achados(texto) == []


@pytest.mark.parametrize(
    "texto, tipo, valor",
    [
        ("Telefone: (91) 00000-0007", "TELEFONE", "(91) 00000-0007"),
        ("Contato telefônico: +55 31 00000 0006", "TELEFONE", "+55 31 00000 0006"),
        ("PIS 201.3830.327-9", "PIS", "201.3830.327-9"),
        ("minha CNH é 123 456 789 00", "CNH", "123 456 789 00"),
        ("título de eleitor nº 123 4567 8901", "TITULO_ELEITOR", "123 4567 8901"),
        ("e-mail d'avila@exemplo.com", "EMAIL", "d'avila@exemplo.com"),
        ("placa abc 2015", "PLACA", "abc 2015"),
    ],
)
def test_rotulo_vale_mais_que_o_formato(texto, tipo, valor):
    assert achados(texto) == [(tipo, valor)]


@pytest.mark.parametrize(
    "texto",
    [
        "carro Fiat Palio, ano 2015, cor prata",
        "vendo carro Uno 2015",
        "CNPJ: [vazio]. Referência do produto: 20000000000441",
        "CPF: [vazio]. Protocolo de atendimento: 80000000249",
        "Medida do equipamento: 900000000 unidades",
    ],
)
def test_ignora_numero_anunciado_como_outra_coisa(texto):
    assert achados(texto) == []


@pytest.mark.parametrize("sep", ["\t", ";", ","])
def test_nascimento_e_rg_em_coluna(sep):
    linhas = [
        ["Nome", "Data de nascimento", "RG", "Admissão"],
        ["Ana", "05/03/1987", "12.345.678-9", "01/02/2020"],
        ["Rui", "1990-01-02 00:00:00", "MG-1.234.567 SSP/MG", "03/04/2021"],
    ]
    texto = "\n".join(sep.join(linha) for linha in linhas)
    assert achados(texto) == [
        ("DATA_NASCIMENTO", "05/03/1987"),
        ("RG", "12.345.678-9"),
        ("DATA_NASCIMENTO", "1990-01-02"),
        ("RG", "MG-1.234.567"),
    ]


def test_coluna_termina_com_a_tabela():
    texto = "Nome;Nascimento\nAna;05/03/1987\n\nReunião;01/02/2020"
    assert achados(texto) == [("DATA_NASCIMENTO", "05/03/1987")]


def test_sobrenome_nascimento_na_celula_nao_e_titulo():
    assert achados("João;Nascimento da Silva\nAna;05/03/2020") == []


@pytest.mark.parametrize(
    "texto", ["solteira, nascida\nem 05/03/1987", "nasceu \r\nno dia 05/03/1987"]
)
def test_nascimento_com_quebra_de_linha(texto):
    assert achados(texto) == [("DATA_NASCIMENTO", "05/03/1987")]


def test_quebra_de_linha_nao_liga_outra_frase():
    assert achados("onde foi nascida\nReunião em 01/02/2020") == []


@pytest.mark.parametrize("quebra", ["\n", " \n", " \r\n"])
def test_dado_quebrado_no_fim_da_linha(quebra):
    telefone = f"(11){quebra}3333-4444"
    data = f"05/03/{quebra}1987"
    assert achados(f"telefone de contato {telefone} ou") == [("TELEFONE", telefone)]
    assert achados(f"nascida em {data}, solteira") == [("DATA_NASCIMENTO", data)]
