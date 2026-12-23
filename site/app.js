"use strict";

const PYODIDE = "https://cdn.jsdelivr.net/pyodide/v0.29.0/full/";

const TIPOS = {
  CPF: "CPF",
  CNPJ: "CNPJ",
  RG: "RG",
  DATA_NASCIMENTO: "Nascimento",
  TELEFONE: "Telefone",
  EMAIL: "E-mail",
  PLACA: "Placa de carro",
  CNH: "CNH",
  TITULO_ELEITOR: "Título de eleitor",
  PIS: "PIS/PASEP",
  CNS: "Cartão do SUS",
  ENDERECO: "Endereço",
  CEP: "CEP",
  CONTA_BANCARIA: "Conta bancária",
  CHAVE_PIX: "Chave Pix",
  CARTAO: "Cartão de crédito",
  RENAVAM: "Renavam",
  CHASSI: "Chassi",
  PASSAPORTE: "Passaporte",
  CERTIDAO: "Certidão",
  RNE: "Registro de estrangeiro",
  PROCESSO: "Processo judicial",
};
const MANUAL = "OCULTO";

const EXEMPLO = `Contrato de locação

Locadora: Marina Duarte Pires, RG 12.345.678-9, CPF 529.982.247-25, nascida em 5 de março de 1987.

Locatário: Otávio Reis Falcão, CPF 111.444.777-36, telefone (11) 98765-4321, e-mail otavio.falcao@exemplo.com.br.

O imóvel fica na Rua das Acácias, 120, apto 31, CEP 01310-100. A garagem fica reservada ao veículo de placa ABC1D23.

O aluguel de R$ 2.350,00 vence todo dia 10 e é pago à Imobiliária Pedra Alta, CNPJ 11.222.333/0001-81. O contrato de número 20260418 começa em 01/02/2027 e dura 30 meses.

Avisos podem ser feitos pelo WhatsApp 11 91234-5678.`;

const $ = (id) => document.getElementById(id);
const entrada = $("entrada");
const saida = $("saida");
const grifo = $("grifo");
const achados = $("achados");

const estado = {
  partes: null, // [[texto, tipo ou null, dígito confere?]] do texto atual
  desligados: new Set(["PROCESSO"]),
  soltos: new Set(),
  palavras: [],
  estilo: "tarja",
  intocado: false, // o exemplo ainda está como veio
  documento: null, // PDF ou imagem aberta, com o lugar de cada trecho
  lendo: "", // o que está sendo feito com o arquivo
  recusa: "", // por que o último arquivo não abriu
  avisos: [],
};

/* Detector: a própria biblioteca Python, num worker para não travar a digitação. */

// Vem de um blob para herdar a política de segurança da página.
const CODIGO_DO_WORKER = `
let pronto;
async function carregar({ pyodide, pacote }) {
  importScripts(pyodide + "pyodide.js");
  const py = await loadPyodide({ indexURL: pyodide });
  const resposta = await fetch(pacote);
  if (!resposta.ok) throw new Error("pacote " + resposta.status);
  py.unpackArchive(await resposta.arrayBuffer(), "zip");
  py.runPython(\`
import json
from leitura import NaoSuportado, ler
from tarja_br import TIPOS, detectar

def partes(texto):
    saida, pos = [], 0
    for a in detectar(texto, TIPOS):
        saida += [[texto[pos:a.inicio], None, None], [a.texto, a.tipo, a.valido]]
        pos = a.fim
    saida.append([texto[pos:], None, None])
    return json.dumps([p for p in saida if p[0]])

def extrair(dados):
    try:
        texto, avisos = ler(dados.to_bytes())
        return json.dumps({"texto": texto, "avisos": avisos})
    except NaoSuportado as erro:
        return json.dumps({"recusa": str(erro)})
    except Exception as erro:
        print(repr(erro))
        return json.dumps({"recusa": "Não consegui ler este arquivo. Ele pode estar danificado."})
\`);
  return { partes: py.globals.get("partes"), extrair: py.globals.get("extrair") };
}
onmessage = async ({ data }) => {
  try {
    if (data.carregar) {
      pronto = carregar(data.carregar);
      await pronto;
      postMessage({ pronto: true });
    } else {
      const py = await pronto;
      if (data.bytes) postMessage({ extraido: JSON.parse(py.extrair(data.bytes)), leitura: data.leitura });
      else postMessage({ id: data.id, partes: JSON.parse(py.partes(data.texto)) });
    }
  } catch (erro) {
    postMessage({ id: data.id, erro: String(erro) });
  }
};`;

let worker;
let carregado = false;
let pedido = 0;
let ocupado = false;
let naFila = false;
let extracao; // leitura de arquivo esperando resposta do worker

function iniciarDetector() {
  worker?.terminate();
  carregado = ocupado = naFila = false;
  const url = URL.createObjectURL(new Blob([CODIGO_DO_WORKER], { type: "text/javascript" }));
  worker = new Worker(url);
  worker.onmessage = ({ data }) => {
    if (data.erro) {
      console.error(data.erro);
      return falhou();
    }
    if (data.pronto) {
      carregado = true;
      return analisar();
    }
    if (data.extraido) {
      if (extracao?.leitura === data.leitura) extracao.ok(data.extraido);
      return;
    }
    ocupado = false;
    if (naFila) return analisar();
    if (data.id !== pedido) return;
    estado.partes = data.partes;
    desenhar();
  };
  worker.onerror = (e) => {
    console.error(e.message);
    falhou();
  };
  worker.postMessage({
    carregar: { pyodide: PYODIDE, pacote: new URL("tarja_br.zip", location.href).href },
  });
}

function falhou() {
  worker.terminate();
  worker = null;
  extracao?.falha(new Recusa("O detector não carregou."));
  estado.partes = null;
  desenhar();
}

function analisar() {
  naFila = ocupado;
  if (!worker || !carregado || ocupado) return;
  if (!entrada.value) {
    estado.partes = [];
    return desenhar();
  }
  ocupado = true;
  worker.postMessage({ id: ++pedido, texto: entrada.value.toWellFormed?.() ?? entrada.value });
}

/* Do resultado do detector ao que está na tela. */

// Um caractere por outro, para as posições continuarem valendo.
const dobrar = (texto) =>
  Array.from({ length: texto.length }, (_, i) => {
    const c = texto[i].normalize("NFD")[0].toLowerCase();
    return c.length === 1 ? c : texto[i];
  }).join("");

const chave = (tipo, texto) => `${tipo} ${dobrar(texto)}`;

function padraoDasPalavras() {
  if (!estado.palavras.length) return null;
  const opcoes = estado.palavras
    .map((p) => dobrar(p).replace(/[.*+?^${}()|[\]\\]/g, "\\$&").replace(/\s+/g, "\\s+"))
    .sort((a, b) => b.length - a.length)
    .join("|");
  return new RegExp(`(?<![\\p{L}\\p{N}])(?:${opcoes})(?![\\p{L}\\p{N}])`, "gu");
}

function* pedacos() {
  const padrao = padraoDasPalavras();
  for (const [texto, tipo, valido] of estado.partes) {
    if (tipo && !estado.desligados.has(tipo)) {
      yield { texto, tipo, valido, solto: estado.soltos.has(chave(tipo, texto)) };
      continue;
    }
    let pos = 0;
    if (padrao) {
      for (const m of dobrar(texto).matchAll(padrao)) {
        if (m.index > pos) yield { texto: texto.slice(pos, m.index) };
        pos = m.index + m[0].length;
        yield { texto: texto.slice(m.index, pos), tipo: MANUAL, solto: false };
      }
    }
    if (pos < texto.length) yield { texto: texto.slice(pos) };
  }
}

const cobrir = ({ texto, tipo }) =>
  estado.estilo === "tarja" ? texto.replace(/[^\n]/gu, "█") : `[${tipo}]`;

const resultado = () =>
  [...pedacos()].map((p) => (p.tipo && !p.solto ? cobrir(p) : p.texto)).join("");

const plural = (n, um, varios) => `${n.toLocaleString("pt-BR")} ${n === 1 ? um : varios}`;

let riscar = false;

function desenhar() {
  clearTimeout(demora);
  const atual = estado.partes !== null;
  const total = {};
  let tarjados = 0;
  let digitoErrado = 0;

  saida.classList.toggle("espera", !atual || !estado.partes.length);
  saida.classList.toggle("etiqueta", estado.estilo === "etiqueta");
  saida.classList.toggle("riscando", riscar && atual);
  const doc = estado.documento;
  saida.classList.toggle("folheada", !!doc && atual);
  $("mesa").classList.toggle("com-paginas", !!doc);
  mostrarLeitura();

  if (atual) {
    const direita = document.createDocumentFragment();
    const esquerda = document.createDocumentFragment();
    const camadas = doc?.paginas.map(() => document.createDocumentFragment());
    let pos = 0;
    for (const p of pedacos()) {
      const inicio = pos;
      pos += p.texto.length;
      if (!p.tipo) {
        if (!doc) direita.append(p.texto);
        esquerda.append(p.texto);
        continue;
      }
      total[p.tipo] = (total[p.tipo] ?? 0) + 1;
      if (p.valido === false) digitoErrado++;
      const nome = TIPOS[p.tipo] ?? "Tarjado por você";
      const el = document.createElement("span");
      el.className = p.solto ? "solto" : "tarja";
      el.tabIndex = 0;
      el.setAttribute("role", "button");
      el.setAttribute("aria-label", p.solto ? `${nome} à mostra: ${p.texto}. Tarjar` : `${nome} tarjado. Mostrar`);
      el.title = p.solto ? `${nome}: clique para tarjar` : `${nome}: clique para mostrar`;
      // O dado coberto não vai para a página: selecionar e copiar não o revela.
      el.textContent = p.solto ? p.texto : cobrir(p);
      if (!p.solto) el.style.setProperty("--n", Math.min(tarjados++, 14));
      el.dataset.dado = p.tipo;
      el.dataset.indice = String(itens.push(p) - 1);
      if (doc) {
        doc.caixas(inicio, pos).forEach((caixa, i) => {
          const pedaco = i ? el.cloneNode() : el;
          pedaco.textContent = estado.estilo === "etiqueta" && !p.solto ? (TIPOS[p.tipo] ?? "Oculto") : "";
          if (i) pedaco.tabIndex = -1;
          camadas[caixa.pagina].append(posicionar(pedaco, caixa));
        });
      } else direita.append(el);
      if (p.solto) esquerda.append(p.texto);
      else {
        const m = document.createElement("mark");
        m.textContent = p.texto;
        esquerda.append(m);
      }
    }
    // Uma quebra final só ocupa linha se houver algo depois dela.
    esquerda.append("\n");
    if (doc) {
      doc.paginas.forEach((pagina, n) => {
        for (const desenho of pagina.desenhos) camadas[n].append(tarjaDesenhada(pagina, desenho));
        tarjados += pagina.desenhos.length;
        folhaDe(pagina, n).lastElementChild.replaceChildren(camadas[n]);
        direita.append(pagina.folha);
      });
      const altura = saida.scrollTop;
      saida.replaceChildren(direita);
      saida.scrollTop = altura;
    } else {
      if (!estado.partes.length) direita.append("O texto tarjado aparece aqui.");
      saida.replaceChildren(direita);
    }
    grifo.replaceChildren(esquerda);
    grifo.scrollTop = entrada.scrollTop;
    riscar = false;
  } else {
    grifo.textContent = "";
    saida.textContent =
      worker && !estado.lendo ? "Baixando o detector (cerca de 5 MB, só na primeira visita). Seu texto continua aqui no navegador." : "";
  }

  // Contagem do que existe no texto, mesmo do que está desligado.
  const contagem = { ...total };
  for (const [, tipo] of estado.partes ?? []) {
    if (tipo && estado.desligados.has(tipo)) contagem[tipo] = (contagem[tipo] ?? 0) + 1;
  }
  let encontrados = 0;
  for (const linha of linhasDeTipo) {
    const n = contagem[linha.dataset.tipo] ?? 0;
    const tem = n > 0;
    encontrados += tem;
    const lugar = tem ? $("tipos") : $("tipos-ausentes");
    if (linha.parentElement !== lugar) linha.remove();
    linha.classList.toggle("tem", tem);
    const ir = linha.querySelector("button");
    ir.textContent = n.toLocaleString("pt-BR");
    ir.hidden = !tem;
    ir.disabled = estado.desligados.has(linha.dataset.tipo);
    ir.setAttribute("aria-label", `${plural(n, "encontrado", "encontrados")}. Ir para o próximo: ${TIPOS[linha.dataset.tipo]}`);
  }
  // Na ordem de sempre, sem tirar do lugar a linha que tem o foco.
  for (const lugar of [$("tipos"), $("tipos-ausentes")]) {
    linhasDeTipo
      .filter((l) => (l.classList.contains("tem") ? $("tipos") : $("tipos-ausentes")) === lugar)
      .forEach((l, i) => lugar.children[i] !== l && lugar.insertBefore(l, lugar.children[i] ?? null));
  }
  const faltam = linhasDeTipo.length - encontrados;
  $("nenhum").hidden = encontrados > 0;
  $("ausentes").hidden = !faltam;
  $("ausentes").firstElementChild.textContent = encontrados
    ? `${plural(faltam, "tipo não apareceu", "tipos não apareceram")}`
    : "Tipos procurados";
  $("resumo-tipos").textContent = tarjados ? plural(tarjados, "tarja", "tarjas") : "";

  achados.classList.toggle("falhou", !worker || !!estado.recusa);
  if (!worker) {
    const tentar = document.createElement("button");
    tentar.type = "button";
    tentar.textContent = "Tentar de novo";
    tentar.onclick = () => {
      iniciarDetector();
      desenhar();
    };
    achados.replaceChildren("O detector não carregou. Confira a conexão. ", tentar);
  } else if (estado.recusa) {
    achados.textContent = estado.recusa;
  } else if (estado.lendo) {
    achados.textContent = estado.lendo;
  } else if (!atual) {
    achados.textContent = "Preparando o detector…";
  } else if (!estado.partes.length && !doc) {
    achados.textContent = "Cole ou escreva um texto.";
  } else if (!tarjados) {
    achados.textContent = "Nenhum dado tarjado. Confira nomes e endereços.";
  } else {
    const aviso = digitoErrado ? `, ${digitoErrado === 1 ? "um" : digitoErrado} com dígito que não confere` : "";
    achados.textContent = `${plural(tarjados, "dado tarjado", "dados tarjados")}${aviso}. Confira nomes e endereços.`;
  }
  $("avisos").textContent = estado.lendo ? "" : estado.avisos.join(" ");
  const conferindo = $("folhas").dataset.aba === "original";
  const mouse = matchMedia("(any-pointer: fine)").matches;
  $("dica").textContent = !doc
    ? "Clique ou toque numa tarja para mostrar o dado. Selecione um trecho para tarjar."
    : conferindo
      ? "Em amarelo, o que vai ser coberto. Procure o que faltou."
      : mouse
        ? "Clique numa tarja para tirar. Arraste sobre a página para cobrir assinatura, foto ou o que faltou."
        : "Toque numa tarja para tirar. Use Cobrir área para assinatura e foto.";
  $("dica").hidden = !tarjados && !doc;
  $("cobrir").hidden = !doc || !matchMedia("(any-pointer: coarse)").matches;
  if (!doc) cobrirComToque(false);
  document.querySelector('[data-aba="original"]').textContent = doc ? "Conferir" : "Original";
  mostrarPagina();
  $("copiar").disabled = !atual || !estado.partes.length || !!estado.lendo;
  $("baixar").disabled = !atual || !(estado.partes.length || doc) || !!estado.lendo;
}

const telaMesa = () => document.body.dataset.tela === "mesa";

function mostrarTela(tela) {
  if (document.body.dataset.tela === tela) return;
  document.body.dataset.tela = tela;
  $(tela === "mesa" ? "lugar-mesa" : "lugar-inicio").append(achados);
  scrollTo(0, 0);
}

function mostrarLeitura() {
  const painel = $("lendo");
  painel.hidden = !estado.lendo;
  painel.firstElementChild.textContent = estado.lendo;
  const [, n, total] = /(\d+) de (\d+)/.exec(estado.lendo) ?? [];
  painel.querySelector("i").style.transform = `scaleX(${total ? (n - 0.5) / total : 0.06})`;
}

function mostrarPagina() {
  const total = estado.documento?.paginas.length ?? 0;
  let atual = 1;
  if (total > 1) {
    const meio = saida.getBoundingClientRect().top + saida.clientHeight / 2;
    saida.querySelectorAll(".pagina").forEach((p, i) => p.getBoundingClientRect().top <= meio && (atual = i + 1));
  }
  const palavra = document.createElement("span");
  palavra.textContent = "Página ";
  $("onde").replaceChildren(...(total > 1 ? [palavra, `${atual} de ${total}`] : []));
}

let ultimoIdo;
function irParaProximo(tipo) {
  mostrarAba(estado.documento ? $("folhas").dataset.aba : "tarjado");
  const todos = [...saida.querySelectorAll(`[data-dado="${tipo}"]:not([tabindex="-1"])`)];
  if (!todos.length) return;
  const n = ultimoIdo?.tipo === tipo ? (ultimoIdo.n + 1) % todos.length : 0;
  ultimoIdo = { tipo, n };
  const el = todos[n];
  if (estreita.matches) $("opcoes").open = false;
  el.scrollIntoView({ block: "center" });
  saida.querySelector(".achado")?.classList.remove("achado");
  el.classList.add("achado");
}

/* Páginas do arquivo aberto */

function posicionar(el, { x, y, w, h }) {
  el.style.left = `${x * 100}%`;
  el.style.top = `${y * 100}%`;
  el.style.width = `${w * 100}%`;
  el.style.height = `${h * 100}%`;
  return el;
}

function folhaDe(pagina, n) {
  if (pagina.folha) return pagina.folha;
  const folha = document.createElement("div");
  folha.className = "pagina";
  folha.style.aspectRatio = `${pagina.w} / ${pagina.h}`;
  const imagem = document.createElement("img");
  imagem.src = pagina.url;
  imagem.alt = `Página ${n + 1}`;
  imagem.draggable = false;
  const camada = document.createElement("div");
  camada.className = "camada";
  camada.addEventListener("pointerdown", (e) => desenharTarja(e, pagina, camada));
  folha.append(imagem, camada);
  return (pagina.folha = folha);
}

function tarjaDesenhada(pagina, desenho) {
  const el = document.createElement("span");
  el.className = "tarja";
  el.tabIndex = 0;
  el.setAttribute("role", "button");
  el.setAttribute("aria-label", "Área tarjada por você. Tirar");
  el.title = "Tarjado por você: clique para tirar";
  const tirar = () => {
    pagina.desenhos = pagina.desenhos.filter((d) => d !== desenho);
    redesenhar();
  };
  el.onclick = tirar;
  el.onkeydown = (e) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      tirar();
    }
  };
  return posicionar(el, desenho);
}

function desenharTarja(e, pagina, camada) {
  // No toque, arrastar é rolar a página, a não ser com "Cobrir área" ligado.
  if (e.target !== camada || e.button || (e.pointerType === "touch" && !cobrindo)) return;
  e.preventDefault();
  const area = camada.getBoundingClientRect();
  const limitar = (v) => Math.min(1, Math.max(0, v));
  const ponto = (ev) => [limitar((ev.clientX - area.left) / area.width), limitar((ev.clientY - area.top) / area.height)];
  const [x0, y0] = ponto(e);
  const previa = document.createElement("span");
  previa.className = "tarja previa";
  camada.append(previa);
  camada.setPointerCapture(e.pointerId);
  let desenho;
  camada.onpointermove = (ev) => {
    const [x, y] = ponto(ev);
    desenho = { x: Math.min(x, x0), y: Math.min(y, y0), w: Math.abs(x - x0), h: Math.abs(y - y0) };
    posicionar(previa, desenho);
  };
  camada.onpointerup = camada.onpointercancel = (ev) => {
    camada.onpointermove = camada.onpointerup = camada.onpointercancel = null;
    previa.remove();
    const visivel = desenho && desenho.w * area.width > 4 && desenho.h * area.height > 4;
    if (ev.type === "pointerup" && visivel) {
      pagina.desenhos.push(desenho);
      redesenhar();
    }
  };
}

let cobrindo = false;
function cobrirComToque(sim) {
  cobrindo = sim;
  $("cobrir").setAttribute("aria-pressed", String(sim));
  $("cobrir").textContent = sim ? "Pronto" : "Cobrir área";
  saida.classList.toggle("cobrindo", sim);
}
$("cobrir").onclick = () => {
  mostrarAba("tarjado");
  cobrirComToque(!cobrindo);
};

const itens = [];
function redesenhar() {
  itens.length = 0;
  if (estado.partes) desenhar();
}

/* Entrada de texto */

let espera;
let demora;
function mudou() {
  // Enquanto o resultado novo não chega, não dá para copiar o antigo.
  $("copiar").disabled = $("baixar").disabled = true;
  grifo.replaceChildren();
  itens.length = 0;
  pedido++;
  clearTimeout(espera);
  clearTimeout(demora);
  espera = setTimeout(analisar, 120);
  demora = setTimeout(() => carregado && (achados.textContent = "Analisando…"), 600);
}

let leitura = 0;

function nomear(nome) {
  $("titulo").textContent = $("titulo").title = nome || "Seu texto";
}

function trocarTexto(texto, intocado = false) {
  entrada.value = texto;
  entrada.scrollTop = saida.scrollTop = 0;
  estado.soltos.clear();
  estado.documento?.soltar();
  estado.documento = null;
  estado.avisos = [];
  estado.lendo = estado.recusa = "";
  ultimoIdo = null;
  leitura++;
  entrada.readOnly = false;
  nomear("");
  estado.intocado = intocado;
  riscar = true;
  mudou();
}

entrada.addEventListener("input", (e) => {
  estado.intocado = false;
  riscar = e.inputType === "insertFromPaste";
  mudou();
});
entrada.addEventListener("focus", () => {
  // Colar por cima do exemplo troca o exemplo.
  if (estado.intocado) setTimeout(() => entrada.select());
});
entrada.addEventListener("scroll", () => (grifo.scrollTop = entrada.scrollTop), { passive: true });

$("exemplo").onclick = () => {
  trocarTexto(EXEMPLO, true);
  mostrarTela("mesa");
};
$("limpar").onclick = () => {
  trocarTexto("");
  estado.palavras = [];
  listarPalavras();
  mostrarAba("tarjado");
  mostrarTela("inicio");
};
$("colar").addEventListener("input", ({ target }) => {
  const texto = target.value;
  target.value = "";
  trocarTexto(texto);
  mostrarTela("mesa");
  // Quem colou quer ver o resultado; quem digita continua digitando.
  mostrarAba(texto.length > 1 ? "tarjado" : "original");
  if (texto.length <= 1) entrada.focus();
});
addEventListener("paste", (e) => {
  const arquivo = e.clipboardData?.files[0];
  const texto = e.clipboardData?.getData("text/plain");
  if (arquivo && !texto) {
    e.preventDefault();
    abrir(arquivo);
  } else if (texto && !telaMesa() && !e.target.closest?.("textarea, input")) {
    e.preventDefault();
    trocarTexto(texto);
    mostrarTela("mesa");
  }
});
// O bloco inteiro abre a escolha; a seleção de texto dentro dele não importa.
$("solta").onclick = (e) => e.target !== $("arquivo") && !e.target.closest("#achados") && $("arquivo").click();
$("arquivo").onchange = ({ target }) => {
  if (target.files[0]) abrir(target.files[0]);
  target.value = "";
};

const extrairTexto = (bytes, esta) =>
  new Promise((ok, falha) => {
    if (!worker) return falha(new Recusa("O detector não carregou."));
    extracao = { leitura: esta, ok, falha };
    worker.postMessage({ bytes, leitura: esta });
  });

const comecaCom = (bytes, texto) => {
  const inicio = new TextDecoder("latin1").decode(bytes.subarray(0, 1024));
  return inicio.includes(texto);
};

async function abrir(arquivo) {
  if (arquivo.size > LIMITE_MB * 1024 * 1024) {
    const mb = (Math.ceil(arquivo.size / 1024 / 102.4) / 10).toLocaleString("pt-BR", { maximumFractionDigits: 1 });
    return recusar(`Este arquivo tem ${mb} MB. O limite é ${LIMITE_MB} MB.`);
  }
  trocarTexto("");
  const esta = leitura;
  const andamento = (frase) => {
    // Outro arquivo foi aberto, ou este foi fechado.
    if (esta !== leitura) throw new DOMException("", "AbortError");
    estado.lendo = achados.textContent = frase;
    mostrarLeitura();
  };
  andamento("Abrindo o arquivo…");
  nomear(arquivo.name);
  mostrarAba("tarjado");
  mostrarTela("mesa");
  let doc;
  let texto;
  let avisos;
  try {
    const bytes = new Uint8Array(await arquivo.arrayBuffer());
    if (comecaCom(bytes, "%PDF-")) doc = await lerPdf(bytes, andamento);
    else if (arquivo.type.startsWith("image/") && arquivo.type !== "image/svg+xml") doc = await lerFoto(arquivo, andamento);
    else {
      const extraido = await extrairTexto(bytes, esta);
      if (extraido.recusa) throw new Recusa(extraido.recusa);
      if (!extraido.texto.trim()) throw new Recusa("Não achei texto neste arquivo.");
      ({ texto, avisos } = extraido);
    }
    if (doc) [texto, avisos] = [doc.texto, [...doc.avisos]];
    if (esta !== leitura) return doc?.soltar();
  } catch (erro) {
    doc?.soltar();
    if (esta !== leitura) return;
    if (!(erro instanceof Recusa)) console.error(erro);
    trocarTexto("");
    return recusar(erro instanceof Recusa ? erro.message : "Não consegui ler este arquivo. Ele pode estar danificado.");
  }
  trocarTexto(texto.replace(/\r\n?/g, "\n"));
  nomear(arquivo.name);
  estado.documento = doc ?? null;
  estado.avisos = avisos;
  // O texto de um PDF está preso ao lugar dele na página.
  entrada.readOnly = !!doc;
}

function recusar(motivo) {
  clearTimeout(espera);
  clearTimeout(demora);
  estado.recusa = motivo;
  if (!entrada.value) {
    estado.partes = [];
    mostrarTela("inicio");
  }
  redesenhar();
}

let dentro = 0;
const temArquivo = (e) => e.dataTransfer?.types.includes("Files");
const soltando = (sim) => $("solte").classList.toggle("visivel", sim);
addEventListener("dragenter", (e) => temArquivo(e) && ++dentro && soltando(true));
addEventListener("dragleave", (e) => temArquivo(e) && --dentro <= 0 && soltando(false));
addEventListener("dragover", (e) => temArquivo(e) && e.preventDefault());
addEventListener("drop", (e) => {
  if (!temArquivo(e)) return;
  e.preventDefault();
  dentro = 0;
  soltando(false);
  if (e.dataTransfer.files[0]) abrir(e.dataTransfer.files[0]);
});

/* Saída */

function alternar(el) {
  const p = itens[el.dataset.indice];
  if (!p) return;
  const indice = [...saida.querySelectorAll("[data-indice]")].indexOf(el);
  if (p.tipo === MANUAL) {
    const alvo = dobrar(p.texto).replace(/\s+/g, " ");
    estado.palavras = estado.palavras.filter((w) => dobrar(w) !== alvo);
    listarPalavras();
  } else {
    const k = chave(p.tipo, p.texto);
    if (!estado.soltos.delete(k)) estado.soltos.add(k);
  }
  redesenhar();
  if (p.tipo !== MANUAL) saida.querySelectorAll("[data-indice]")[indice]?.focus({ preventScroll: true });
}
saida.addEventListener("click", (e) => {
  const el = e.target.closest("[data-indice]");
  if (el && getSelection().isCollapsed) alternar(el);
});
saida.addEventListener("keydown", (e) => {
  if ((e.key === "Enter" || e.key === " ") && e.target.matches("[data-indice]")) {
    e.preventDefault();
    alternar(e.target);
  }
});

let avisoDeCopia;
$("copiar").onclick = async () => {
  const rotulo = $("copiar").firstElementChild;
  try {
    await navigator.clipboard.writeText(resultado());
    rotulo.textContent = "Copiado";
  } catch {
    rotulo.textContent = "Não copiou";
  }
  clearTimeout(avisoDeCopia);
  avisoDeCopia = setTimeout(() => (rotulo.textContent = "Copiar texto"), 1600);
};
function tarjasDasPaginas() {
  const tarjas = [];
  let pos = 0;
  for (const p of pedacos()) {
    const inicio = pos;
    pos += p.texto.length;
    if (!p.tipo || p.solto) continue;
    const rotulo = estado.estilo === "etiqueta" ? (TIPOS[p.tipo] ?? "Oculto") : "";
    for (const caixa of estado.documento.caixas(inicio, pos)) tarjas.push({ ...caixa, rotulo });
  }
  estado.documento.paginas.forEach((p, pagina) => tarjas.push(...p.desenhos.map((d) => ({ ...d, pagina }))));
  return tarjas;
}

$("baixar").onclick = async () => {
  const rotulo = $("baixar").firstElementChild;
  const paginas = estado.documento
    ? paginasTarjadas(estado.documento, tarjasDasPaginas())
    : paginasDeTexto([...pedacos()], (p) => (estado.estilo === "etiqueta" ? cobrir(p) : ""));
  $("baixar").disabled = true;
  try {
    const link = document.createElement("a");
    link.href = URL.createObjectURL(await escreverPdf(paginas, (n) => (rotulo.textContent = `Página ${n}…`)));
    // O nome original pode ter dado pessoal.
    link.download = "documento-tarjado.pdf";
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 10000);
    rotulo.textContent = "PDF baixado";
  } catch (erro) {
    console.error(erro);
    rotulo.textContent = "Não deu certo";
  }
  $("baixar").disabled = false;
  setTimeout(() => (rotulo.textContent = "Baixar PDF"), 1600);
};

/* Tarjar o que o detector não encontra, como nomes */

function incluirPalavra(palavra) {
  const limpa = palavra.trim().replace(/\s+/g, " ");
  if (!limpa) return;
  if (!estado.palavras.some((p) => dobrar(p) === dobrar(limpa))) estado.palavras.push(limpa);
  listarPalavras();
  redesenhar();
}
function listarPalavras() {
  $("palavras").replaceChildren(
    ...estado.palavras.map((p) => {
      const li = document.createElement("li");
      const nome = document.createElement("span");
      const tirar = document.createElement("button");
      nome.textContent = p;
      tirar.type = "button";
      tirar.className = "texto";
      tirar.textContent = "Tirar";
      tirar.setAttribute("aria-label", `Tirar ${p}`);
      tirar.onclick = () => {
        estado.palavras = estado.palavras.filter((w) => w !== p);
        listarPalavras();
        redesenhar();
      };
      li.append(nome, tirar);
      return li;
    }),
  );
}
$("tambem").addEventListener("submit", (e) => {
  e.preventDefault();
  incluirPalavra($("palavra").value);
  $("palavra").value = "";
});

const flutuante = $("flutuante");
let selecionado = "";
document.addEventListener("selectionchange", () => {
  const s = getSelection();
  const texto = s.isCollapsed ? "" : s.toString().trim();
  const naSaida =
    !estado.documento &&
    s.rangeCount && saida.contains(s.anchorNode) && saida.contains(s.focusNode) && !saida.classList.contains("espera");
  selecionado = naSaida && texto.length <= 120 && !/[█\n]/.test(texto) ? texto : "";
  flutuante.hidden = !selecionado;
  if (!selecionado) return;
  const r = s.getRangeAt(0).getBoundingClientRect();
  flutuante.style.left = `${Math.max(8, Math.min(r.left, innerWidth - flutuante.offsetWidth - 8))}px`;
  flutuante.style.top = `${r.bottom + 8 + flutuante.offsetHeight < innerHeight ? r.bottom + 8 : r.top - flutuante.offsetHeight - 8}px`;
});
flutuante.addEventListener("pointerdown", (e) => e.preventDefault());
flutuante.onclick = () => {
  const texto = selecionado;
  getSelection().removeAllRanges();
  incluirPalavra(texto);
};
saida.addEventListener(
  "scroll",
  () => {
    flutuante.hidden = true;
    mostrarPagina();
  },
  { passive: true },
);

/* Opções */

const linhasDeTipo = Object.entries(TIPOS).map(([tipo, nome]) => {
  const linha = document.createElement("div");
  linha.className = "tipo";
  linha.dataset.tipo = tipo;
  const caixa = document.createElement("input");
  caixa.type = "checkbox";
  caixa.checked = !estado.desligados.has(tipo);
  caixa.onchange = () => {
    if (caixa.checked) estado.desligados.delete(tipo);
    else estado.desligados.add(tipo);
    redesenhar();
  };
  const rotulo = document.createElement("label");
  rotulo.append(caixa, nome);
  const ir = document.createElement("button");
  ir.type = "button";
  ir.title = "Ir para o próximo";
  ir.onclick = () => irParaProximo(tipo);
  linha.append(rotulo, ir);
  return linha;
});

function escolher(grupo, atributo, valor) {
  for (const b of document.querySelectorAll(`${grupo} button`)) {
    b.setAttribute("aria-pressed", String(b.dataset[atributo] === valor));
  }
}
document.querySelector(".estilos").onclick = ({ target }) => {
  if (!target.dataset.estilo) return;
  estado.estilo = target.dataset.estilo;
  escolher(".estilos", "estilo", estado.estilo);
  redesenhar();
};
function mostrarAba(aba) {
  $("folhas").dataset.aba = aba;
  escolher(".abas", "aba", aba);
  grifo.scrollTop = entrada.scrollTop;
  saida.classList.toggle("conferindo", aba === "original");
}
document.querySelector(".abas").onclick = ({ target }) => {
  if (!target.dataset.aba) return;
  mostrarAba(target.dataset.aba);
  if (target.dataset.aba === "original") cobrirComToque(false);
  redesenhar();
};

const estreita = matchMedia("(max-width: 1000px)");
const dobrarOpcoes = () => ($("opcoes").open = !estreita.matches);
estreita.addEventListener("change", dobrarOpcoes);
dobrarOpcoes();

$("lugar-inicio").append(achados);
iniciarDetector();
trocarTexto("");
desenhar();
