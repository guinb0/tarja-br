"""Pede a um modelo de linguagem textos fictícios com lacunas (só para manutenção)."""

import json
import os
import re
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

SAIDA, *MODELOS = sys.argv[1:]
SITUACOES = [
    "pedido de informação a uma prefeitura",
    "reclamação sobre conta de água ou luz",
    "denúncia em ouvidoria",
    "mensagem informal de WhatsApp, com erros de digitação",
    "e-mail formal de um escritório de advocacia",
    "ficha cadastral com campos e valores",
    "atendimento em posto de saúde",
    "recurso de multa de trânsito",
    "anotação de RH sobre admissão de funcionário",
    "chamado de suporte técnico de uma loja virtual",
]
LACUNAS = [
    "CPF",
    "CNPJ",
    "CNH",
    "TITULO_ELEITOR",
    "PIS",
    "CNS",
    "TELEFONE",
    "EMAIL",
    "PLACA",
    "RG",
    "DATA_NASCIMENTO",
    "PROCESSO",
    "PROTOCOLO",
    "DATA",
    "VALOR",
    "NOTA_FISCAL",
]
PEDIDO = """Escreva 6 textos fictícios e variados em português do Brasil: {situacao}.
Cada um tem de 2 a 6 frases. No lugar de qualquer dado, use uma destas lacunas entre
chaves: {lacunas}. Use de 2 a 5 lacunas por texto e varie bastante o jeito de
apresentar cada dado (às vezes sem dizer o nome do documento). Nunca escreva você
mesmo números de documento, telefone, e-mail, placa ou data. {{DATA}} é uma data
qualquer, nunca a de nascimento. Dê preferência a {{RG}} e {{DATA_NASCIMENTO}}.
Responda só com um array JSON de 6 strings."""


def pedir(modelo: str, situacao: str) -> list[str]:
    lacunas = ", ".join("{" + x + "}" for x in LACUNAS)
    corpo = {
        "model": modelo,
        "temperature": 1,
        "max_tokens": 6000,
        "reasoning": {"enabled": False},
        "messages": [
            {
                "role": "user",
                "content": PEDIDO.format(situacao=situacao, lacunas=lacunas),
            }
        ],
    }
    req = urllib.request.Request(
        "https://openrouter.ai/api/v1/chat/completions",
        json.dumps(corpo).encode(),
        {
            "Authorization": f"Bearer {os.environ['OPENROUTER_API_KEY']}",
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=60) as r:
        resposta = json.load(r)
    print(situacao, "US$", resposta.get("usage", {}).get("cost"), file=sys.stderr)
    texto = resposta["choices"][0]["message"]["content"] or ""
    return json.loads(texto[texto.index("[") : texto.rindex("]") + 1])


def tentar(situacao: str) -> list[str]:
    for modelo in MODELOS:
        try:
            return [t for t in pedir(modelo, situacao) if isinstance(t, str)]
        except (OSError, ValueError, KeyError, TypeError) as erro:
            print(situacao, modelo, "falhou:", erro, file=sys.stderr)
    return []


def aproveitavel(texto: str) -> bool:
    """Recusa lacuna inventada e texto em que o modelo escreveu dados por conta."""
    lacunas = set(re.findall(r"\{(\w+)\}", texto))
    dado_escrito = re.search(r"@|\d(?:[ ./-]{0,3}\d){6}|[A-Z]{3}-?\d", texto)
    return lacunas <= set(LACUNAS) and not dado_escrito


textos: list[str] = []
with ThreadPoolExecutor(3) as grupo:
    for lote in grupo.map(tentar, SITUACOES):
        textos += [t for t in lote if aproveitavel(t)]
        if textos:
            Path(__file__).with_name(SAIDA).write_text(
                json.dumps(textos, ensure_ascii=False, indent=1) + "\n", "utf-8"
            )
print(len(textos), "textos aproveitados", file=sys.stderr)
