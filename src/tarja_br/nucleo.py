import re
import unicodedata
from bisect import bisect, bisect_left
from collections.abc import Callable, Collection
from dataclasses import dataclass
from itertools import accumulate, chain
from typing import Literal

from .detectores import (
    DETECTORES,
    MINIMO_DE_CELULAS,
    OPCIONAIS,
    TELEFONE_EM_CELULA,
    TELEFONE_SEGUINTE,
    TIPOS,
    Detector,
)
from .documentos import documentos
from .locais import locais
from .rotulados import rotulados
from .tabela import telefones_em_coluna

_JANELA_ANTES = 40
_JANELA_ANTES_SEM_NUMERO = 60
_JANELA_DEPOIS = 16

# Trocas de um caractere por outro, para que as posições continuem valendo.
_TRADUCAO = str.maketrans(
    {
        **dict.fromkeys("\u2010\u2011\u2012\u2013\u2014\u2212", "-"),
        **dict.fromkeys("\u00a0\u2007\u2009\u202f", " "),
        **{chr(0xFF10 + i): str(i) for i in range(10)},
    }
)

_CONTEXTOS = {
    d.tipo: re.compile(rf"(?<![a-z0-9])(?:{d.contexto})(?![a-z])") for d in DETECTORES
}
_LIGACAO = re.compile(r"\s{0,3}(?:\(|(?:para|de|do|da|no|pra)\s)")
_DIGITO = re.compile(r"[0-9]")
_DATA_E_HORA = re.compile(
    r"(?:19|20)[0-9]{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12][0-9]|3[01])"
    r"(?:[01][0-9]|2[0-3])[0-5][0-9][0-5][0-9]"
)
_SEPARADOR = re.compile(r"[^0-9A-Za-z]")

# Palavras que anunciam um número que não é dado pessoal, logo antes dele.
_NUMERO_NEUTRO = re.compile(
    r"(?<![a-z])(?:protocolo|processo|chamado|notificacao|autuacao|pedido|boleto"
    r"|nota fiscal|nf-?e?|codigo|rastreio|medidor|contrato|encomenda|produto|lote"
    r"|patrimonio|sku|medida|nire|referencia)"
    r"(?:[ ]d[eao][ ][a-z]{3,12})?(?:[ ](?:tecnico|e|eh))?"
    r"[ ]?(?:n[o.\u00ba\u00b0]{0,2}|numero)?[ :.=#]{0,3}$"
)
# "(14108541924).jpg": número de catálogo em nome de arquivo.
_EXTENSAO = re.compile(r"\)?\.(?:jpe?g|png|svg|gif|webp|tiff?|html?)(?![a-z0-9])")
# Chave de acesso de nota fiscal: 44 dígitos em grupos de 4.
_CHAVE_NFE = re.compile(r"(?<![0-9])[0-9]{4}(?:[ ][0-9]{4}){10}(?![0-9])")

_FINAL_DE_TELEFONE = re.compile(
    r"[ ]?/[ ]?(?!(?:19|20)[0-9]{2})[0-9]{4}(?![0-9]|[/.-][0-9])"
)
# Número no meio de um link não é documento.
_LINK = re.compile(r"https?://[^\s]{0,150}$")

Substituto = Callable[["Achado"], str]


@dataclass(frozen=True)
class Achado:
    """
    Um dado pessoal encontrado. ``valido`` diz se o dígito verificador confere;
    é ``None`` para tipos que não têm dígito verificador.
    """

    tipo: str
    inicio: int
    fim: int
    texto: str
    valido: bool | None


def _sem_acento(texto: str) -> str:
    """Minúsculas sem acento, mantendo um caractere por caractere."""
    if texto.isascii():
        return texto.lower()
    return texto.translate(
        {ord(c): unicodedata.normalize("NFD", c)[0].lower()[:1] for c in set(texto)}
    )


class _Contextos:
    """Palavras que anunciam um dado ("CPF", "tel"...), localizadas uma vez só."""

    def __init__(self, texto: str) -> None:
        self._texto = texto
        self._citados = sorted(
            (m.end(), m.start(), tipo)
            for tipo, padrao in _CONTEXTOS.items()
            for m in padrao.finditer(texto)
        )

    def cita(self, tipo: str) -> bool:
        return any(t == tipo for _, _, t in self._citados)

    def neutro(self, inicio: int, fim: int) -> bool:
        if _EXTENSAO.match(self._texto, fim) or _LINK.search(
            self._texto[max(0, inicio - 160) : inicio]
        ):
            return True
        antes = self._texto[max(0, inicio - 30) : inicio]
        return _NUMERO_NEUTRO.search(antes) is not None

    def perto_de(self, inicio: int, fim: int) -> str | None:
        """Tipo citado mais perto do trecho, dando preferência ao que vem antes."""
        i = bisect(self._citados, inicio, key=lambda c: c[0])
        if i:
            final, comeco, tipo = self._citados[i - 1]
            # Mais longe que isso, o rótulo já pode ser de outro número.
            livre = not _DIGITO.search(self._texto, final, inicio)
            janela = _JANELA_ANTES_SEM_NUMERO if livre else _JANELA_ANTES
            if comeco >= inicio - janela:
                return tipo
        if i < len(self._citados) and _LIGACAO.match(self._texto, fim):
            final, _, tipo = self._citados[i]
            if final <= fim + _JANELA_DEPOIS:
                return tipo
        return None


def _avaliar(
    detector: Detector, trecho: str, forte: bool, contexto: str | None
) -> tuple[int, bool | None] | None:
    valido = None
    if detector.validar:
        valido = detector.validar(_SEPARADOR.sub("", trecho).upper())
    no_contexto = contexto == detector.tipo
    if not (forte or no_contexto or (detector.dv_basta and valido)):
        return None
    return 4 * no_contexto + 2 * (valido is True) + forte, valido


def _sem_pedacos(candidatos: list[tuple[int, Achado]]) -> list[tuple[int, Achado]]:
    """
    Descarta o que é só um pedaço de um documento válido maior. Sem isso, oito
    dígitos com cara de telefone deixariam vazar o resto de um CNS.
    """
    validos = sorted((a.inicio, a.fim) for _, a in candidatos if a.valido)
    inicios = [inicio for inicio, _ in validos]
    alcance = list(accumulate((fim for _, fim in validos), max))

    def pedaco(a: Achado) -> bool:
        antes, ate = bisect_left(inicios, a.inicio), bisect(inicios, a.inicio)
        return bool(
            (antes and alcance[antes - 1] >= a.fim)
            or (ate and alcance[ate - 1] > a.fim)
        )

    return [c for c in candidatos if not pedaco(c[1])]


def _com_telefones_seguintes(
    achados: list[Achado], texto: str, normal: str
) -> list[Achado]:
    completos: list[Achado] = []
    for i, a in enumerate(achados):
        completos.append(a)
        limite = achados[i + 1].inicio if i + 1 < len(achados) else len(texto)
        while completos[-1].tipo == "TELEFONE":
            m = TELEFONE_SEGUINTE.match(normal, completos[-1].fim)
            if not m or m.end() > limite:
                break
            inicio, fim = m.span("numero")
            completos.append(Achado("TELEFONE", inicio, fim, texto[inicio:fim], None))
        # "3333-4444/4445": o final do segundo número faz parte do telefone.
        ultimo = completos[-1]
        if (
            ultimo.tipo == "TELEFONE"
            and (m := _FINAL_DE_TELEFONE.match(normal, ultimo.fim))
            and m.end() <= limite
        ):
            completos[-1] = Achado(
                "TELEFONE",
                ultimo.inicio,
                m.end(),
                texto[ultimo.inicio : m.end()],
                None,
            )
    return completos


def detectar(texto: str, tipos: Collection[str] | None = None) -> list[Achado]:
    """
    Devolve os dados pessoais encontrados, na ordem em que aparecem. Sem ``tipos``,
    procura todos menos os ``OPCIONAIS``.
    """
    if tipos is not None and (desconhecidos := set(tipos) - set(TIPOS)):
        raise ValueError(
            f"Tipos desconhecidos: {sorted(desconhecidos)}. Use: {list(TIPOS)}"
        )
    normal = texto.translate(_TRADUCAO)
    base = _sem_acento(normal)
    contextos = _Contextos(base)
    # Mesmo comprimento, para não deslocar as posições.
    normal = _CHAVE_NFE.sub(lambda m: "#" * len(m[0]), normal)
    candidatos: list[tuple[int, Achado]] = []
    for detector in DETECTORES:
        for padrao, forte in ((detector.forte, True), (detector.fraco, False)):
            if padrao is None:
                continue
            for m in padrao.finditer(normal):
                contexto = contextos.perto_de(*m.span())
                avaliacao = _avaliar(detector, m.group(), forte, contexto)
                if avaliacao is None:
                    continue
                pontos, valido = avaliacao
                # Um CPF válido fica: na dúvida, é melhor mascarar.
                if (
                    m.group().isdigit()
                    and not (detector.tipo == "CPF" and valido)
                    and (
                        contextos.neutro(*m.span())
                        or (
                            contexto != detector.tipo
                            and _DATA_E_HORA.fullmatch(m.group())
                        )
                    )
                ):
                    continue
                inicio, fim = m.span()
                achado = Achado(detector.tipo, inicio, fim, texto[inicio:fim], valido)
                candidatos.append((pontos, achado))

    # O rótulo colado ao valor é a evidência mais forte: ganha das outras.
    candidatos += [
        (8, Achado(tipo, inicio, fim, texto[inicio:fim], None))
        for tipo, inicio, fim in rotulados(normal, base)
    ]
    candidatos += [
        (pontos, Achado(tipo, inicio, fim, texto[inicio:fim], valido))
        for pontos, tipo, inicio, fim, valido in chain(
            locais(normal, base), documentos(normal, base)
        )
    ]
    if contextos.cita("TELEFONE"):
        celulas = [m.span("numero") for m in TELEFONE_EM_CELULA.finditer(normal)]
        if len(celulas) < MINIMO_DE_CELULAS:
            celulas = []
        candidatos += [
            (0, Achado("TELEFONE", inicio, fim, texto[inicio:fim], None))
            for inicio, fim in {*celulas, *telefones_em_coluna(normal)}
        ]

    candidatos = _sem_pedacos(candidatos)
    candidatos.sort(key=lambda c: (-c[0], c[1].inicio - c[1].fim, c[1].inicio))
    escolhidos: list[Achado] = []
    for _, a in candidatos:
        i = bisect(escolhidos, a.inicio, key=lambda b: b.inicio)
        livre_antes = i == 0 or escolhidos[i - 1].fim <= a.inicio
        if livre_antes and (i == len(escolhidos) or escolhidos[i].inicio >= a.fim):
            escolhidos.insert(i, a)
    escolhidos = _com_telefones_seguintes(escolhidos, texto, normal)
    # O filtro vem depois da disputa: um CPF não vira telefone só porque o
    # usuário pediu apenas telefones.
    return [
        a
        for a in escolhidos
        if (a.tipo in tipos if tipos is not None else a.tipo not in OPCIONAIS)
    ]


def mascarar(
    texto: str,
    tipos: Collection[str] | None = None,
    estilo: Literal["etiqueta", "tarja"] | Substituto = "etiqueta",
) -> str:
    """
    Troca cada dado por ``[TIPO]`` (``"etiqueta"``), por blocos do mesmo tamanho
    (``"tarja"``) ou pelo que a função recebida em ``estilo`` devolver.
    """
    if callable(estilo):
        trocar = estilo
    elif estilo == "etiqueta":
        trocar = lambda a: f"[{a.tipo}]"
    elif estilo == "tarja":
        trocar = lambda a: "█" * len(a.texto)
    else:
        raise ValueError(f"Estilo desconhecido: {estilo!r}")
    partes, pos = [], 0
    for a in detectar(texto, tipos):
        partes += [texto[pos : a.inicio], trocar(a)]
        pos = a.fim
    return "".join([*partes, texto[pos:]])
