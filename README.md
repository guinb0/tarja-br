# tarja-br

Encontra e mascara dados pessoais brasileiros em texto. Python 3.11+, sem dependências.

**[Use no navegador](https://tarjabr.guinb.com.br/)**: cole um texto ou abra um PDF,
foto ou documento do Office (até 20 MB e 50 páginas) e baixe o PDF tarjado, sem texto
escondido nem metadados. Tudo roda na própria página; nada é enviado a lugar nenhum.

```
pip install git+https://github.com/guinb0/tarja-br
```

```python
from tarja_br import detectar, mascarar

mascarar("Sou a Ana, CPF 529.982.247-25, tel (11) 98765-4321")
# 'Sou a Ana, CPF [CPF], tel [TELEFONE]'

detectar("CPF 529.982.247-26")
# [Achado(tipo='CPF', inicio=4, fim=18, texto='529.982.247-26', valido=False)]
```

`mascarar` aceita `tipos=["CPF"]` para limitar o que é trocado e
`estilo="tarja"` (blocos do mesmo tamanho) ou uma função sua.

## O que encontra

CPF, CNPJ (numérico e alfanumérico), CNH, título de eleitor, PIS/PASEP, CNS,
telefone, e-mail, placa (antiga e Mercosul), endereço, CEP, conta bancária, chave Pix
aleatória, cartão de crédito, Renavam, chassi, passaporte, certidões de nascimento,
casamento e óbito (matrícula) e registro de estrangeiro (RNE/CRNM).

Número de processo judicial é opcional, porque quem lê costuma precisar dele: peça com
`detectar(texto, TIPOS)` ou `tipos=["PROCESSO"]`.

O endereço é coberto da rua ao número, com complemento e bairro quando dá para
reconhecer; cidade e estado ficam. Rua sem número só conta depois de palavras como
"endereço" ou "residente". Agência e conta exigem o rótulo ("agência", "conta", "c/c");
a chave Pix aleatória é ignorada em links e depois de palavras como "id" e "job". O
cartão com dígito errado só conta se estiver em grupos ("4111 1111 1111 1112").
Passaporte e registro de estrangeiro exigem o rótulo; Renavam, o rótulo ou um chassi
ou uma placa por perto.

RG e data de nascimento também, mas **só com o rótulo por perto** ("RG 12.345.678-9",
"nascida em 5 de março de 1987"). O RG não tem formato nem dígito verificador
nacional; sem rótulo, ele e uma data qualquer passam sem ser mascarados.

Um número é aceito pela pontuação própria do documento, pelo dígito verificador ou
por uma palavra próxima ("CPF", "tel"...). Documento com dígito errado, mas
identificado no texto, também é mascarado: costuma ser erro de digitação.

## O que não encontra

**Nomes de pessoas, matrículas e registros profissionais (CRM, OAB).** Nenhum detector automático acha tudo: revise antes de publicar um documento.

## Medição

Textos escritos por modelos de linguagem, com lacunas preenchidas por dados sorteados.
Os números são de `bench/final.json` (54 textos, 20 sorteios cada). Ele foi separado
antes das últimas melhorias, mas revelou um erro que foi corrigido depois; não é,
portanto, um teste totalmente cego.

| Tipo | Dados | Mascarados | Tipo certo | Excessos |
|---|---:|---:|---:|---:|
| CPF | 160 | 100,0% | 100,0% | 0 |
| CNPJ | 120 | 100,0% | 100,0% | 0 |
| CNH | 100 | 100,0% | 94,0% | 1 |
| TITULO_ELEITOR | 100 | 100,0% | 100,0% | 0 |
| PIS | 60 | 100,0% | 100,0% | 0 |
| CNS | 100 | 100,0% | 100,0% | 1 |
| TELEFONE | 200 | 99,0% | 99,0% | 0 |
| EMAIL | 180 | 100,0% | 100,0% | 0 |
| PLACA | 120 | 100,0% | 100,0% | 0 |
| TOTAL | 1140 | 99,8% | 99,3% | 2 |

RG e data de nascimento têm um conjunto à parte, `bench/rg_nascimento.json`. Nos trechos
com rótulo, 94% dos dois foram mascarados; nos sem rótulo, nenhum, como esperado. Esse
conjunto também serviu para um ajuste, então não é um teste cego.

São textos sintéticos, com documentos sempre válidos. Em textos reais, espere
resultado pior.

### Contra gabaritos de terceiros

Conjuntos fictícios anotados por outras pessoas, no Hugging Face: `brennocm/PII-BR`,
`ai-safety-brazil/pii-br-synthetic`, `JoaoVCO/brgliner-pii-synthetic`,
`arthrod/gliner-opf-ptbr-pii-bench-v1` (val_5k) e `guardion/BR-Agentic-PII-Benchmark`.
São cerca de 99 mil textos e 127 mil dados dos tipos cobertos.

| Tipo | Dados | Mascarados na 1ª medição | Depois das correções |
|---|---:|---:|---:|
| CPF | 27576 | 99,6% | 99,6% |
| CNPJ | 18992 | 99,9% | 99,9% |
| EMAIL | 23350 | 99,9% | 100,0% |
| PLACA | 691 | 99,9% | 99,9% |
| TELEFONE | 27431 | 39,1% | 97,8% |
| DATA_NASCIMENTO | 22299 | 58,9% | 93,4% |
| RG | 3943 | 70,0% | 77,6% |
| PIS | 1284 | 39,2% | 84,7% |
| CNH | 410 | 77,3% | 96,6% |
| CNS | 555 | 94,1% | 94,1% |
| TITULO_ELEITOR | 381 | 97,6% | 99,0% |
| TOTAL | 126912 | 77,9% | 97,4% |

Endereço, CEP, conta bancária, chave Pix, cartão e Renavam vieram depois e foram medidos nos mesmos
conjuntos, que também serviram para ajustar as regras:

| Tipo | Dados | Mascarados |
|---|---:|---:|
| CONTA_BANCARIA | 874 | 99,9% |
| CEP | 4905 | 98,2% |
| ENDERECO | 7602 | 94,3% |
| CHAVE_PIX | 374 | 100,0% |
| CARTAO | 99 | 99,0% |
| RENAVAM | 661 | 95,6% |

Em endereço conta o trecho até o número, e ficou de fora o `pii-br-synthetic`, com 15934
frases repetidas (todas mascaradas).

Passaporte, certidão e registro de estrangeiro só foram testados com números inventados:
não aparecem nesses conjuntos nem nos documentos públicos.

Na primeira tabela, a última coluna não é um teste cego: os erros da primeira serviram para as correções.
Boa parte do ganho em telefone e PIS vem de números impossíveis ou com pontuação
errada, que agora são aceitos quando há rótulo. Os alarmes falsos caíram de 11752
para 2209.

### Em documentos públicos reais

Também foi testado em cerca de 325 milhões de caracteres: 278 milhões de diários
municipais, 29 milhões do Diário Oficial do DF e 18 milhões de contratos, atas, editais
de leilão, listas de contato, fórum e Wikipédia. Nenhum texto causou erro. Não há gabarito para
esses textos: a comparação foi com uma busca mais larga, revisada por amostra. Os
textos não estão no repositório, porque contêm dados de pessoas.

- **Vai bem:** CNPJ, CPF, e-mail, placa, endereço, CEP, chassi e Renavam.
- **Erra mais:** telefone sem DDD e sem rótulo no meio de uma frase ("3333-4444") e
  número partido entre colunas de um PDF, do qual às vezes só um pedaço é mascarado.
- **Alarmes falsos:** em listas de inscrição ou de dívida, cerca de um em cada onze
  números de 11 dígitos tem, por acaso, dígito verificador de PIS correto e é mascarado
  como PIS. Exigir rótulo deixaria dados reais passarem. Também "LOA 2020", lida como
  placa, e "este blog nasceu em 5 de março de 2010".
- **Quase não testado com dados reais:** passaporte, RNE, chave Pix, cartão, CNS, PIS e
  título de eleitor, que raramente aparecem por extenso em documentos públicos.

**CNH e CPF se confundem:** cerca de 8% das CNHs também são CPFs válidos, porque as
contas dos dígitos são parecidas. Sem rótulo no texto, o dado é mascarado, mas pode
sair com o tipo errado.

## Desenvolvimento

```
uv sync
uv run pytest
uv run python site/montar.py
uv run python -m http.server -d _site
```

A página fica em `site/`, sem etapa de compilação: `montar.py` só copia os arquivos e
empacota a biblioteca, que roda no navegador com o [Pyodide](https://pyodide.org).

## Licença

MIT
