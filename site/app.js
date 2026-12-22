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
};
const MANUAL = "OCULTO";

const EXEMPLO = `Contrato de locação

Locadora: Marina Duarte Pires, RG 12.345.678-9, CPF 529.982.247-25, nascida em 5 de março de 1987.

Locatário: Otávio Reis Falcão, CPF 111.444.777-36, telefone (11) 98765-4321, e-mail otavio.falcao@exemplo.com.br.

A garagem fica reservada ao veículo de placa ABC1D23.

O aluguel de R$ 2.350,00 vence todo dia 10 e é pago à Imobiliária Pedra Alta, CNPJ 11.222.333/0001-81. O contrato de número 20260418 começa em 01/02/2027 e dura 30 meses.

Avisos podem ser feitos pelo WhatsApp 11 91234-5678.`;

const $ = (id) => document.getElementById(id);
const entrada = $("entrada");
const saida = $("saida");
const grifo = $("grifo");
const achados = $("achados");

const estado = {
  partes: null, // [[texto, tipo ou null, dígito confere?]] do texto atual
  desligados: new Set(),
  soltos: new Set(),
  palavras: [],
  estilo: "tarja",
  intocado: false, // o exemplo ainda está como veio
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
  return py.runPython(\`
import json
from tarja_br import detectar

def partes(texto):
    saida, pos = [], 0
    for a in detectar(texto):
        saida += [[texto[pos:a.inicio], None, None], [a.texto, a.tipo, a.valido]]
        pos = a.fim
    saida.append([texto[pos:], None, None])
    return json.dumps([p for p in saida if p[0]])

partes
\`);
}
onmessage = async ({ data }) => {
  try {
    if (data.carregar) {
      pronto = carregar(data.carregar);
      await pronto;
      postMessage({ pronto: true });
    } else {
      const partes = await pronto;
      postMessage({ id: data.id, partes: JSON.parse(partes(data.texto)) });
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

  if (atual) {
    const direita = document.createDocumentFragment();
    const esquerda = document.createDocumentFragment();
    for (const p of pedacos()) {
      if (!p.tipo) {
        direita.append(p.texto);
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
      el.dataset.indice = String(itens.push(p) - 1);
      direita.append(el);
      if (p.solto) esquerda.append(p.texto);
      else {
        const m = document.createElement("mark");
        m.textContent = p.texto;
        esquerda.append(m);
      }
    }
    // Uma quebra final só ocupa linha se houver algo depois dela.
    esquerda.append("\n");
    if (!estado.partes.length) direita.append("O texto tarjado aparece aqui.");
    saida.replaceChildren(direita);
    grifo.replaceChildren(esquerda);
    grifo.scrollTop = entrada.scrollTop;
    riscar = false;
  } else {
    grifo.textContent = "";
    saida.textContent = worker ? "Baixando o detector (cerca de 5 MB, só na primeira visita). Seu texto continua aqui no navegador." : "";
  }

  // Contagem do que existe no texto, mesmo do que está desligado.
  const contagem = { ...total };
  for (const [, tipo] of estado.partes ?? []) {
    if (tipo && estado.desligados.has(tipo)) contagem[tipo] = (contagem[tipo] ?? 0) + 1;
  }
  for (const linha of $("tipos").querySelectorAll(".tipo")) {
    const n = contagem[linha.dataset.tipo] ?? 0;
    linha.classList.toggle("tem", n > 0);
    linha.querySelector("output").textContent = n.toLocaleString("pt-BR");
  }
  const ligados = Object.keys(TIPOS).length - estado.desligados.size;
  $("resumo-tipos").textContent =
    ligados === Object.keys(TIPOS).length ? "Todos os tipos" : `${ligados} de ${Object.keys(TIPOS).length} tipos`;

  achados.classList.toggle("falhou", !worker);
  if (!worker) {
    const tentar = document.createElement("button");
    tentar.type = "button";
    tentar.textContent = "Tentar de novo";
    tentar.onclick = () => {
      iniciarDetector();
      desenhar();
    };
    achados.replaceChildren("O detector não carregou. Confira a conexão. ", tentar);
  } else if (!atual) {
    achados.textContent = "Preparando o detector…";
  } else if (!estado.partes.length) {
    achados.textContent = "Cole um texto para começar.";
  } else if (!tarjados) {
    achados.textContent = "Nenhum dado tarjado. Confira nomes e endereços antes de publicar.";
  } else {
    const aviso = digitoErrado ? `, ${digitoErrado === 1 ? "um" : digitoErrado} com dígito que não confere` : "";
    achados.textContent = `${plural(tarjados, "dado tarjado", "dados tarjados")}${aviso}. Confira nomes e endereços.`;
  }
  $("dica").hidden = !tarjados;
  $("copiar").disabled = $("baixar").disabled = !atual || !estado.partes.length;
}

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

function trocarTexto(texto, intocado = false) {
  entrada.value = texto;
  entrada.scrollTop = saida.scrollTop = 0;
  estado.soltos.clear();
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

$("exemplo").onclick = () => trocarTexto(EXEMPLO, true);
$("limpar").onclick = () => {
  trocarTexto("");
  entrada.focus();
};
$("abrir").onclick = () => $("arquivo").click();
$("arquivo").onchange = ({ target }) => {
  if (target.files[0]) abrir(target.files[0]);
  target.value = "";
};

async function abrir(arquivo) {
  const bytes = new Uint8Array(await arquivo.arrayBuffer());
  if (bytes.subarray(0, 8000).includes(0) || /\.(pdf|docx?|xlsx?|odt)$/i.test(arquivo.name)) {
    achados.textContent = "Só abro arquivos de texto (.txt, .csv, .md). De um PDF ou Word, copie e cole o texto.";
    return;
  }
  let texto;
  try {
    texto = new TextDecoder("utf-8", { fatal: true }).decode(bytes);
  } catch {
    texto = new TextDecoder("windows-1252").decode(bytes);
  }
  trocarTexto(texto);
  mostrarAba("tarjado");
}

const editor = document.querySelector(".editor");
let dentro = 0;
const temArquivo = (e) => e.dataTransfer?.types.includes("Files");
addEventListener("dragenter", (e) => temArquivo(e) && ++dentro && editor.classList.add("arrastando"));
addEventListener("dragleave", (e) => temArquivo(e) && --dentro <= 0 && editor.classList.remove("arrastando"));
addEventListener("dragover", (e) => temArquivo(e) && e.preventDefault());
addEventListener("drop", (e) => {
  if (!temArquivo(e)) return;
  e.preventDefault();
  dentro = 0;
  editor.classList.remove("arrastando");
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
  avisoDeCopia = setTimeout(() => (rotulo.textContent = "Copiar tarjado"), 1600);
};
$("baixar").onclick = () => {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([resultado()], { type: "text/plain;charset=utf-8" }));
  link.download = "tarjado.txt";
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
};

/* Tarjar o que o detector não encontra: nomes, endereços */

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
saida.addEventListener("scroll", () => (flutuante.hidden = true), { passive: true });

/* Opções */

for (const [tipo, nome] of Object.entries(TIPOS)) {
  const linha = document.createElement("label");
  linha.className = "tipo";
  linha.dataset.tipo = tipo;
  const caixa = document.createElement("input");
  caixa.type = "checkbox";
  caixa.checked = true;
  caixa.onchange = () => {
    if (caixa.checked) estado.desligados.delete(tipo);
    else estado.desligados.add(tipo);
    redesenhar();
  };
  const rotulo = document.createElement("span");
  rotulo.textContent = nome;
  linha.append(caixa, rotulo, document.createElement("output"));
  $("tipos").append(linha);
}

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
}
document.querySelector(".abas").onclick = ({ target }) => target.dataset.aba && mostrarAba(target.dataset.aba);

const estreita = matchMedia("(max-width: 1100px)");
const dobrarOpcoes = () => ($("opcoes").open = !estreita.matches);
estreita.addEventListener("change", dobrarOpcoes);
dobrarOpcoes();

iniciarDetector();
trocarTexto(EXEMPLO, true);
desenhar();
