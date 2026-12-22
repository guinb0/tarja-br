"""
Preenche os modelos com dados sorteados e mede acertos, vazamentos e excessos.

Uso: python bench/medir.py validacao.json [-v]
"""

import json
import random
import re
import sys
from collections import Counter
from pathlib import Path

import validate_docbr as docbr

from tarja_br import TIPOS, detectar

RODADAS = 20
r = random.Random(2026)
random.seed(2026)


def n(quantos: int) -> str:
    return "".join(r.choice("0123456789") for _ in range(quantos))


def documento(classe, *cortes: str):
    def gerar() -> str:
        valor = iter(classe.generate())
        molde = r.choice(cortes)
        return "".join(next(valor) if c == "0" else c for c in molde)

    return gerar


def titulo() -> str:
    # A validate-docbr ignora a regra especial de SP e MG (UFs 01 e 02).
    while (valor := docbr.TituloEleitoral().generate())[8:10] in ("01", "02"):
        pass
    return valor if r.random() < 0.5 else f"{valor[:4]} {valor[4:8]} {valor[8:]}"


def telefone() -> str:
    ddd = r.choice(["11", "21", "31", "61", "71", "85", "92", "51"])
    movel = r.random() < 0.8
    a, b = ("9" + r.choice("6789") + n(3) if movel else r.choice("2345") + n(3)), n(4)
    moldes = ["({}) {}-{}", "({}){}-{}", "{} {}-{}", "+55 {} {}-{}", "{}{}{}"]
    return r.choice(moldes).format(ddd, a, b)


def email() -> str:
    nome = r.choice(["ana.souza", "joao_lima", "maria", "contato", "rafael.p"])
    casa = r.choice(["exemplo.com", "exemplo.com.br", "empresa.exemplo.org"])
    return f"{nome}{r.choice(['', n(2)])}@{casa}"


def placa() -> str:
    letras = "".join(r.choice("BCDFGHJKLMNPQRSTVWXYZ") for _ in range(3))
    if r.random() < 0.6:
        return f"{letras}{n(1)}{r.choice('ABCDEFGHIJ')}{n(2)}"
    return f"{letras}-{n(4)}"


def rg() -> str:
    a, b, c = n(2), n(3), n(3)
    moldes = [f"{a}.{b}.{c}-{n(1)}", f"{a}.{b}.{c}-X", f"{a}{b}{c}{n(1)}"]
    return r.choice([*moldes, f"MG-{a}.{b}.{c}", f"{a[0]}.{b}.{c}", n(10)])


def nascimento() -> str:
    dia, mes, ano = r.randint(1, 28), r.randint(1, 12), r.randint(1940, 2008)
    extenso = ["março", "maio", "agosto", "outubro"]
    moldes = [f"{dia:02}/{mes:02}/{ano}"] * 3 + [f"{dia:02}-{mes:02}-{ano}"]
    return r.choice([*moldes, f"{dia} de {r.choice(extenso)} de {ano}"])


def protocolo() -> str:
    """Números que não são dados pessoais, inclusive do tamanho dos documentos."""
    chave_nfe = " ".join(n(4) for _ in range(11))
    simples = [n(k) for k in (8, 10, 11, 12, 14, 15)]
    return r.choice([*simples, f"2026{n(8)}", f"{n(6)}/2026", chave_nfe])


GERADORES = {
    "CPF": documento(
        docbr.CPF(), "000.000.000-00", "000.000.000-00", "00000000000", "000 000 000 00"
    ),
    "CNPJ": documento(docbr.CNPJ(), "00.000.000/0000-00", "00000000000000"),
    "CNH": documento(docbr.CNH(), "00000000000"),
    "TITULO_ELEITOR": titulo,
    "PIS": documento(docbr.PIS(), "000.00000.00-0", "00000000000"),
    "CNS": documento(docbr.CNS(), "000 0000 0000 0000", "000000000000000"),
    "TELEFONE": telefone,
    "EMAIL": email,
    "PLACA": placa,
    "RG": rg,
    "DATA_NASCIMENTO": nascimento,
    "PROCESSO": lambda: r.choice(
        [f"{n(7)}-{n(2)}.2026.8.26.{n(4)}", f"{n(5)}-{n(8)}/2026-{n(2)}"]
    ),
    "PROTOCOLO": protocolo,
    "DATA": lambda: f"{r.randint(1, 28):02}/{r.randint(1, 12):02}/2026",
    "VALOR": lambda: f"R$ {r.randint(1, 9)}.{n(3)},{n(2)}",
    "NOTA_FISCAL": lambda: n(r.choice([6, 9])),
}


def preencher(modelo: str) -> tuple[str, list[tuple[str, int, int]]]:
    texto, gabarito, pos = "", [], 0
    for m in re.finditer(r"\{(\w+)\}", modelo):
        texto += modelo[pos : m.start()]
        valor = GERADORES[m[1]]()
        if m[1] in TIPOS:
            gabarito.append((m[1], len(texto), len(texto) + len(valor)))
        texto, pos = texto + valor, m.end()
    return texto + modelo[pos:], gabarito


modelos = json.loads(Path(__file__).with_name(sys.argv[1]).read_text("utf-8"))
contas = {t: Counter() for t in TIPOS}
exemplos: list[str] = []
for modelo in modelos * RODADAS:
    texto, gabarito = preencher(modelo)
    encontrados = detectar(texto)
    for tipo, ini, fim in gabarito:
        cobre = [a for a in encontrados if a.inicio <= ini and a.fim >= fim]
        caso = "vazou" if not cobre else "ok" if cobre[0].tipo == tipo else "trocou"
        contas[tipo][caso] += 1
        if caso != "ok":
            exemplos.append(f"{caso} {tipo}: …{texto[max(0, ini - 45) : fim + 12]!r}")
    for a in encontrados:
        if not any(a.inicio < fim and a.fim > ini for _, ini, fim in gabarito):
            contas[a.tipo]["excesso"] += 1
            exemplos.append(
                f"excesso {a.tipo}: …{texto[max(0, a.inicio - 45) : a.fim + 12]!r}"
            )

print(f"{len(modelos)} modelos x {RODADAS} rodadas")
print(f"{'tipo':15}{'total':>7}{'mascarado':>11}{'tipo certo':>12}{'excessos':>10}")
soma: Counter[str] = Counter()
for tipo, c in contas.items():
    soma += c
    total = c["ok"] + c["trocou"] + c["vazou"]
    if total:
        print(
            f"{tipo:15}{total:7}{(total - c['vazou']) / total:11.1%}"
            f"{c['ok'] / total:12.1%}{c['excesso']:10}"
        )
total = soma["ok"] + soma["trocou"] + soma["vazou"]
print(
    f"{'TOTAL':15}{total:7}{(total - soma['vazou']) / total:11.1%}"
    f"{soma['ok'] / total:12.1%}{soma['excesso']:10}"
)
if "-v" in sys.argv:
    r.shuffle(exemplos)
    print(*exemplos[:45], sep="\n")
