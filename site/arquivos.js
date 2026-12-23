"use strict";

/* Lê PDF e imagem guardando onde cada trecho está na página, e escreve o PDF tarjado.
   O PDF final só tem a imagem das páginas: não sobra texto, anexo nem metadado do original. */

const CDN = "https://cdn.jsdelivr.net/npm/";
const PDFJS = `${CDN}pdfjs-dist@5.4.149/`;
const TESSERACT = `${CDN}tesseract.js@7.0.0/dist/`;

const LIMITE_MB = 20;
const LIMITE_PAGINAS = 50;
const LADO_MAXIMO = 2600;
const A4 = { w: 595.28, h: 841.89 };

/** Erro cuja mensagem é mostrada ao usuário. */
class Recusa extends Error {}

function novaTela(w, h) {
  const tela = document.createElement("canvas");
  tela.width = Math.round(w);
  tela.height = Math.round(h);
  const ctx = tela.getContext("2d");
  ctx.fillStyle = "#fff";
  ctx.fillRect(0, 0, tela.width, tela.height);
  return [tela, ctx];
}

const emJpeg = (tela, qualidade) =>
  new Promise((ok, falha) =>
    tela.toBlob((b) => (b ? ok(b) : falha(new Error("tela grande demais"))), "image/jpeg", qualidade),
  );

/* Texto do documento, montado aos poucos junto com o lugar de cada trecho. */
class Documento {
  texto = "";
  trechos = []; // { i, f, pagina, caixa(de, ate) -> {x, y, w, h} em fração da página }
  paginas = [];
  avisos = new Set();

  escrever(texto, caixa) {
    const i = this.texto.length;
    // Um por um, para as posições continuarem valendo.
    this.texto += texto.replace(/[\r\n\0]/g, " ");
    if (caixa) this.trechos.push({ i, f: this.texto.length, pagina: this.paginas.length, caixa });
  }
  quebrar(n = 1) {
    if (this.texto && !this.texto.endsWith("\n".repeat(n))) this.texto += "\n";
    if (n > 1 && this.texto && !this.texto.endsWith("\n".repeat(n))) this.quebrar(n);
  }
  async fecharPagina(tela, w, h) {
    const blob = await emJpeg(tela, 0.9);
    this.paginas.push({ blob, url: URL.createObjectURL(blob), w, h, px: tela.width, desenhos: [] });
    this.quebrar(2);
  }
  soltar() {
    for (const p of this.paginas) URL.revokeObjectURL(p.url);
  }

  /** Retângulos que cobrem o texto de i a f, um por linha de cada página. */
  caixas(i, f) {
    let a = 0;
    let b = this.trechos.length;
    while (a < b) {
      const m = (a + b) >> 1;
      if (this.trechos[m].f <= i) a = m + 1;
      else b = m;
    }
    const saida = [];
    for (; a < this.trechos.length && this.trechos[a].i < f; a++) {
      const t = this.trechos[a];
      const r = t.caixa(Math.max(i, t.i) - t.i, Math.min(f, t.f) - t.i);
      const antes = saida.at(-1);
      const mesmaLinha =
        antes?.pagina === t.pagina &&
        Math.abs(antes.y + antes.h / 2 - r.y - r.h / 2) < Math.min(antes.h, r.h) / 2 &&
        r.x >= antes.x &&
        r.x - (antes.x + antes.w) < 0.03;
      if (mesmaLinha) {
        const y = Math.min(antes.y, r.y);
        antes.h = Math.max(antes.y + antes.h, r.y + r.h) - y;
        antes.y = y;
        antes.w = Math.max(antes.x + antes.w, r.x + r.w) - antes.x;
      } else saida.push({ pagina: t.pagina, ...r });
    }
    return saida;
  }
}

/* OCR */

let ocrPronto;
function iniciarOcr() {
  ocrPronto ??= new Promise((ok, falha) => {
    const script = document.createElement("script");
    script.src = `${TESSERACT}tesseract.min.js`;
    script.onload = ok;
    script.onerror = () => falha(new Recusa("O leitor de imagens não carregou. Confira a conexão e tente de novo."));
    document.head.append(script);
  })
    .then(() => Tesseract.createWorker("por", 1, { workerPath: `${TESSERACT}worker.min.js` }))
    .catch((erro) => {
      ocrPronto = null;
      throw erro;
    });
  return ocrPronto;
}

/** Acrescenta ao documento as palavras vistas na imagem. */
async function lerImagem(doc, tela) {
  const ocr = await iniciarOcr();
  const { data } = await ocr.recognize(tela, {}, { blocks: true, text: false });
  const linhas = (data.blocks ?? []).flatMap((b) => b.paragraphs.flatMap((p) => p.lines));
  for (const linha of linhas) {
    let escreveu = false;
    for (const { text, bbox } of linha.words) {
      const folga = (bbox.y1 - bbox.y0) * 0.15;
      const r = {
        x: (bbox.x0 - folga) / tela.width,
        y: (bbox.y0 - folga) / tela.height,
        w: (bbox.x1 - bbox.x0 + 2 * folga) / tela.width,
        h: (bbox.y1 - bbox.y0 + 2 * folga) / tela.height,
      };
      if (escreveu) doc.escrever(" ");
      // A palavra inteira é coberta: o OCR não separa bem as letras.
      doc.escrever(text, () => ({ ...r }));
      escreveu = true;
    }
    if (escreveu) doc.quebrar();
  }
  doc.avisos.add("Parte do texto foi lida de imagem e pode ter erros. Confira cada página.");
}

/* PDF */

let pdfjsPronto;
function iniciarPdfjs() {
  pdfjsPronto ??= import(`${PDFJS}legacy/build/pdf.min.mjs`)
    .then((pdfjs) => {
      pdfjs.GlobalWorkerOptions.workerSrc = `${PDFJS}legacy/build/pdf.worker.min.mjs`;
      return pdfjs;
    })
    .catch(() => {
      pdfjsPronto = null;
      throw new Recusa("O leitor de PDF não carregou. Confira a conexão e tente de novo.");
    });
  return pdfjsPronto;
}

const transformar = ([a, b, c, d, e, f], [x, y]) => [a * x + c * y + e, b * x + d * y + f];

/**
 * Segue os comandos de desenho da página e devolve cada letra onde ela é desenhada.
 * O getTextContent do pdf.js não serve: ele pula hífens e separa letras espaçadas.
 */
async function examinar(pdfjs, pagina, visao, ignoradas) {
  const { OPS, Util } = pdfjs;
  const { fnArray, argsArray } = await pagina.getOperatorList();
  const imagens = new Set([OPS.paintImageXObject, OPS.paintInlineImageXObject, OPS.paintImageMaskXObject]);
  const repetidas = new Set([
    OPS.paintImageXObjectRepeat,
    OPS.paintImageMaskXObjectRepeat,
    OPS.paintInlineImageXObjectGroup,
    OPS.paintImageMaskXObjectGroup,
  ]);
  const letras = [];
  const pilha = [];
  let e = { m: visao.transform, tamanho: 0, letra: 0, palavra: 0, escala: 1, entrelinha: 0, altura: 0 };
  let matriz = [1, 0, 0, 1, 0, 0];
  let linha = [0, 0];
  let [x, y] = [0, 0];
  const figuras = [];
  let pulando = false;

  const mover = (dx, dy) => {
    linha = [linha[0] + dx, linha[1] + dy];
    [x, y] = linha;
  };
  const trocarFonte = ([nome, tamanho]) => {
    e.fonte = pagina.commonObjs.has(nome) ? pagina.commonObjs.get(nome) : null;
    e.tamanho = tamanho;
  };
  const escrever = (glifos) => {
    const m = Util.transform(e.m, matriz);
    const avanco = e.tamanho * (e.fonte?.fontMatrix?.[0] ?? 0.001);
    const vertical = e.fonte?.vertical;
    const largos = glifos.filter((g) => g?.width);
    // Fonte desenhada (Type 3) não diz o tamanho da letra; a largura média dá a ideia.
    const corpo = e.fonte?.isType3Font
      ? (2.2 * Math.abs(avanco) * largos.reduce((s, g) => s + g.width, 0)) / (largos.length || 1)
      : Math.abs(e.tamanho);
    for (const g of glifos) {
      if (typeof g === "number") {
        if (vertical) y += (g * e.tamanho) / 1000;
        else x -= ((g * e.tamanho) / 1000) * e.escala;
        continue;
      }
      if (!g) continue;
      const espaco = e.letra + (g.isSpace ? e.palavra : 0);
      let largura = g.width * avanco * e.escala;
      let origem = [x, y + e.altura];
      if (vertical) {
        origem = [x - largura / 2, y - 0.88 * corpo];
        y -= (g.vmetric ? -g.vmetric[0] : 1000) * avanco + espaco;
      } else x += largura + espaco * e.escala;
      let texto = (g.unicode ?? "").replace(/\u00ad/g, "-").replace(/\p{Cf}/gu, "");
      if (/[\uFB00-\uFB4F\uFF00-\uFFEF]/.test(texto)) texto = texto.normalize("NFKC");
      if (!texto || pulando) continue;
      largura ||= 0.001 * corpo;
      const p = transformar(m, origem);
      const fim = transformar(m, [origem[0] + largura, origem[1]]);
      const cima = transformar(m, [origem[0], origem[1] + corpo]);
      letras.push({ texto, p, fim, cima: [cima[0] - p[0], cima[1] - p[1]], vertical });
    }
  };

  fnArray.forEach((op, i) => {
    const args = argsArray[i] ?? [];
    switch (op) {
      case OPS.save:
        pilha.push({ ...e });
        break;
      case OPS.restore:
      case OPS.paintFormXObjectEnd:
        e = pilha.pop() ?? e;
        break;
      case OPS.transform:
        e.m = Util.transform(e.m, args);
        break;
      case OPS.paintFormXObjectBegin:
        pilha.push({ ...e });
        if (args[0]) e.m = Util.transform(e.m, args[0]);
        break;
      case OPS.beginAnnotation:
        pilha.push({ ...e });
        e.m = Util.transform(Util.transform(visao.transform, args[2]), args[3]);
        pulando = ignoradas.has(args[0]);
        break;
      case OPS.endAnnotation:
        e = pilha.pop() ?? e;
        pulando = false;
        break;
      case OPS.setGState:
        for (const [chave, valor] of args[0] ?? []) if (chave === "Font") trocarFonte(valor);
        break;
      case OPS.setFont:
        trocarFonte(args);
        break;
      case OPS.setCharSpacing:
        e.letra = args[0];
        break;
      case OPS.setWordSpacing:
        e.palavra = args[0];
        break;
      case OPS.setHScale:
        e.escala = args[0] / 100;
        break;
      case OPS.setLeading:
        e.entrelinha = -args[0];
        break;
      case OPS.setTextRise:
        e.altura = args[0];
        break;
      case OPS.beginText:
        matriz = [1, 0, 0, 1, 0, 0];
        linha = [0, 0];
        [x, y] = linha;
        break;
      case OPS.setTextMatrix:
        matriz = args[0].length ? args[0] : args;
        linha = [0, 0];
        [x, y] = linha;
        break;
      case OPS.setLeadingMoveText:
        e.entrelinha = args[1];
        mover(args[0], args[1]);
        break;
      case OPS.moveText:
        mover(args[0], args[1]);
        break;
      case OPS.nextLine:
        mover(0, e.entrelinha);
        break;
      case OPS.showText:
        escrever(args[0]);
        break;
      default:
        if (imagens.has(op)) {
          const cantos = [[0, 0], [1, 0], [0, 1], [1, 1]].map((q) => transformar(e.m, q));
          const [xs, ys] = [0, 1].map((k) => cantos.map((q) => q[k]));
          const [x0, x1] = [Math.max(0, Math.min(...xs)), Math.min(visao.width, Math.max(...xs))];
          const [y0, y1] = [Math.max(0, Math.min(...ys)), Math.min(visao.height, Math.max(...ys))];
          if (x1 > x0 && y1 > y0) figuras.push([x0, y0, x1 - x0, y1 - y0]);
        } else if (repetidas.has(op)) figuras.push([0, 0, visao.width, visao.height]);
    }
  });
  return { letras, figuras };
}

/** Junta as letras em linhas, na ordem em que foram desenhadas. */
function emLinhas(letras) {
  const linhas = [];
  let antes;
  for (const l of letras) {
    const corpo = Math.hypot(...l.cima) || 1;
    const [dx, dy] = [l.fim[0] - l.p[0], l.fim[1] - l.p[1]];
    const n = Math.hypot(dx, dy) || 1;
    const u = l.vertical ? [-l.cima[0] / corpo, -l.cima[1] / corpo] : [dx / n, dy / n];
    const v = [-u[1], u[0]];
    let vao = 0;
    let continua = false;
    if (antes) {
      const base = l.vertical
        ? [antes.p[0] + u[0] * antes.corpo, antes.p[1] + u[1] * antes.corpo]
        : antes.fim;
      const d = [l.p[0] - base[0], l.p[1] - base[1]];
      vao = (d[0] * u[0] + d[1] * u[1]) / corpo;
      const maior = Math.max(corpo, antes.corpo);
      const desvio = Math.abs(d[0] * v[0] + d[1] * v[1]) / maior;
      continua = u[0] * antes.u[0] + u[1] * antes.u[1] > 0.99 && desvio < 0.5 && vao > -1;
      // Negrito feito desenhando a mesma letra duas vezes.
      const mesma = Math.hypot(l.p[0] - antes.p[0], l.p[1] - antes.p[1]) < 0.1 * corpo;
      if (mesma && l.texto === antes.texto) continue;
    }
    antes = { ...l, corpo, u, vao: continua ? vao : 0 };
    if (continua) linhas.at(-1).push(antes);
    else linhas.push([antes]);
  }
  return linhas;
}

/** Texto da linha e, para cada caractere dele, a letra desenhada. */
function escreverLinha(doc, linha, visao) {
  const vaos = linha.slice(1).map((l) => l.vao).sort((a, b) => a - b);
  // Em texto espaçado, o vão comum entre letras não é espaço entre palavras.
  const comum = Math.min(0.5, Math.max(0, vaos[vaos.length >> 1] ?? 0));
  let texto = "";
  const donos = [];
  linha.forEach((l, i) => {
    if (i && l.vao > comum + 0.18 && !/\s$/.test(texto) && !/^\s/.test(l.texto)) {
      texto += " ";
      donos.push(null);
    }
    // Vão largo separa colunas de tabela; o detector espera ao menos dois espaços.
    while (i && l.vao > comum + 1 && !/\s\s$/.test(texto)) {
      texto += " ";
      donos.push(null);
    }
    texto += l.texto;
    for (let k = 0; k < l.texto.length; k++) donos.push(l);
  });
  if (!texto.trim()) return null;
  const caixa = (de, ate) => {
    const usados = donos.slice(de, ate).filter(Boolean);
    const xs = [];
    const ys = [];
    for (const { p, fim, cima, u, corpo } of usados.length ? usados : linha) {
      const folga = 0.08 * corpo;
      for (const [q, lado] of [[p, -folga], [fim, folga]]) {
        for (const h of [-0.28, 0.98]) {
          xs.push(q[0] + u[0] * lado + cima[0] * h);
          ys.push(q[1] + u[1] * lado + cima[1] * h);
        }
      }
    }
    const [x0, y0] = [Math.min(...xs), Math.min(...ys)];
    return {
      x: x0 / visao.width,
      y: y0 / visao.height,
      w: (Math.max(...xs) - x0) / visao.width,
      h: (Math.max(...ys) - y0) / visao.height,
    };
  };
  doc.quebrar();
  doc.escrever(texto, caixa);
  return caixa(0, texto.length);
}

async function lerPdf(bytes, andamento) {
  const pdfjs = await iniciarPdfjs();
  const doc = new Documento();
  let pdf;
  try {
    pdf = await pdfjs.getDocument({
      data: bytes,
      isEvalSupported: false,
      cMapUrl: `${PDFJS}cmaps/`,
      cMapPacked: true,
      standardFontDataUrl: `${PDFJS}standard_fonts/`,
      wasmUrl: `${PDFJS}wasm/`,
      iccUrl: `${PDFJS}iccs/`,
    }).promise;
  } catch (erro) {
    if (erro?.name === "PasswordException") throw new Recusa("Este PDF tem senha. Salve uma cópia sem senha e abra de novo.");
    if (erro?.name === "InvalidPDFException") throw new Recusa("Este PDF está danificado.");
    throw erro;
  }
  try {
    if (pdf.numPages > LIMITE_PAGINAS) {
      throw new Recusa(`Este PDF tem ${pdf.numPages} páginas. O limite é ${LIMITE_PAGINAS}: divida o arquivo e abra em partes.`);
    }
    for (let n = 1; n <= pdf.numPages; n++) {
      andamento(`Lendo página ${n} de ${pdf.numPages}…`);
      await lerPagina(pdfjs, doc, await pdf.getPage(n), () =>
        andamento(`Lendo a imagem da página ${n} de ${pdf.numPages}. Pode levar alguns segundos…`),
      );
    }
    return doc;
  } catch (erro) {
    doc.soltar();
    throw erro;
  } finally {
    pdf.loadingTask.destroy();
  }
}

async function lerPagina(pdfjs, doc, pagina, avisarOcr) {
  const natural = pagina.getViewport({ scale: 1 });
  const escala = Math.min(200 / 72, LADO_MAXIMO / Math.max(natural.width, natural.height));
  const visao = pagina.getViewport({ scale: escala });
  const [tela, ctx] = novaTela(visao.width, visao.height);
  await pagina.render({ canvas: tela, canvasContext: ctx, viewport: visao }).promise;

  const notas = (await pagina.getAnnotations()).filter(
    (n) => (n.subtype === "Widget" && ["Tx", "Ch"].includes(n.fieldType)) || n.subtype === "FreeText",
  );
  const { letras, figuras } = await examinar(pdfjs, pagina, visao, new Set(notas.map((n) => n.id)));
  const escrito = letras.map((l) => l.texto).join("");
  const ilegiveis = escrito.match(/[\uE000-\uF8FF\uFFFD\u0000-\u0008]/g)?.length ?? 0;
  // Fonte sem tabela de letras devolve lixo: melhor ler a imagem.
  const confiavel = ilegiveis <= escrito.length * 0.1;
  const conhecidas = confiavel ? emLinhas(letras).map((l) => escreverLinha(doc, l, visao)).filter(Boolean) : [];
  // Campos de formulário e notas aparecem na página, mas não no texto dela.
  for (const nota of notas) {
    const campo = nota.subtype === "Widget";
    const valor = campo ? [nota.fieldValue].flat().join(" ") : nota.contentsObj?.str;
    if (!valor?.trim() || nota.hidden) continue;
    const [x0, y0, x1, y1] = visao.convertToViewportRectangle(nota.rect);
    const r = {
      x: Math.min(x0, x1) / visao.width,
      y: Math.min(y0, y1) / visao.height,
      w: Math.abs(x1 - x0) / visao.width,
      h: Math.abs(y1 - y0) / visao.height,
    };
    doc.quebrar();
    if (campo) doc.escrever(`${nota.alternativeText || nota.fieldName || ""}: `);
    doc.escrever(valor, () => ({ ...r }));
    conhecidas.push(r);
  }
  const area = figuras.reduce((soma, [, , w, h]) => soma + w * h, 0) / (visao.width * visao.height);
  const inteira = !confiavel || escrito.trim().length < 20;
  if (inteira || area > 0.01) {
    avisarOcr();
    doc.quebrar();
    // Só as figuras, e sem o texto que já se conhece: ler a página toda leva minutos.
    const [folha, f] = novaTela(tela.width, tela.height);
    for (const [x, y, w, h] of inteira ? [[0, 0, tela.width, tela.height]] : figuras) {
      f.drawImage(tela, x, y, w, h, x, y, w, h);
    }
    for (const c of conhecidas) f.fillRect(c.x * tela.width, c.y * tela.height, c.w * tela.width, c.h * tela.height);
    await lerImagem(doc, folha);
  }
  await doc.fecharPagina(tela, natural.width, natural.height);
  pagina.cleanup();
}

/* Imagem */

async function lerFoto(arquivo, andamento) {
  let foto;
  try {
    foto = await createImageBitmap(arquivo);
  } catch {
    throw new Recusa("Este navegador não abre este tipo de imagem. Salve como JPG ou PNG.");
  }
  andamento("Lendo a imagem. Pode levar alguns segundos…");
  const escala = Math.min(1, LADO_MAXIMO / Math.max(foto.width, foto.height));
  const [tela, ctx] = novaTela(foto.width * escala, foto.height * escala);
  ctx.drawImage(foto, 0, 0, tela.width, tela.height);
  foto.close();
  const doc = new Documento();
  await lerImagem(doc, tela);
  const pontos = Math.min(A4.h / Math.max(tela.width, tela.height), 0.75);
  await doc.fecharPagina(tela, tela.width * pontos, tela.height * pontos);
  return doc;
}

/* Escrita do PDF */

const FONTE = '"Archivo", system-ui, sans-serif';

/** Páginas do documento original com as tarjas pintadas por cima. */
async function* paginasTarjadas(doc, tarjas) {
  for (const [n, pagina] of doc.paginas.entries()) {
    const imagem = await createImageBitmap(pagina.blob);
    const [tela, ctx] = novaTela(imagem.width, imagem.height);
    ctx.drawImage(imagem, 0, 0);
    imagem.close();
    for (const t of tarjas) {
      if (t.pagina !== n) continue;
      const x = Math.floor(t.x * tela.width);
      const y = Math.floor(t.y * tela.height);
      const w = Math.ceil(t.w * tela.width) + 1;
      const h = Math.ceil(t.h * tela.height) + 1;
      ctx.fillStyle = "#111";
      ctx.fillRect(x, y, w, h);
      if (t.rotulo) {
        ctx.font = `500 ${Math.min(h * 0.62, 60)}px ${FONTE}`;
        if (ctx.measureText(t.rotulo).width < w * 0.96) {
          ctx.fillStyle = "#fff";
          ctx.textAlign = "center";
          ctx.textBaseline = "middle";
          ctx.fillText(t.rotulo, x + w / 2, y + h / 2);
        }
      }
    }
    yield { tela, w: pagina.w, h: pagina.h };
  }
}

/** Folhas A4 com texto corrido, para o que não tem páginas próprias. */
async function* paginasDeTexto(pedacos, rotulo) {
  await document.fonts.load(`16px ${FONTE}`);
  const ESCALA = 150 / 72;
  const corpo = 11 * ESCALA;
  const linha = corpo * 1.55;
  const margem = 56 * ESCALA;
  const [largura, altura] = [A4.w * ESCALA, A4.h * ESCALA];
  const direita = largura - margem;
  let tela, ctx, x, y;
  const abrir = () => {
    [tela, ctx] = novaTela(largura, altura);
    ctx.font = `400 ${corpo}px ${FONTE}`;
    ctx.textBaseline = "alphabetic";
    ctx.fillStyle = "#111";
    [x, y] = [margem, margem + corpo];
  };
  abrir();
  const pronta = () => ({ tela, w: A4.w, h: A4.h });
  const quebrar = () => {
    x = margem;
    y += linha;
    return y > altura - margem;
  };
  for (const p of pedacos) {
    const tarjado = p.tipo && !p.solto;
    const partes = tarjado ? p.texto.split(/(\n)/) : p.texto.split(/(\n|\t|[ \u00a0]+)/);
    for (const parte of partes) {
      if (!parte) continue;
      if (parte === "\n") {
        if (quebrar()) {
          yield pronta();
          abrir();
        }
      } else if (parte === "\t") {
        const passo = 48 * ESCALA;
        x = margem + (Math.floor((x - margem) / passo) + 1) * passo;
      } else if (tarjado) {
        const nome = rotulo(p);
        let falta = nome ? ctx.measureText(nome).width + corpo * 0.6 : [...parte].length * corpo * 0.56;
        while (falta > 0) {
          if (x + Math.min(falta, direita - margem) > direita + 1 && x > margem && quebrar()) {
            yield pronta();
            abrir();
          }
          const w = Math.min(falta, direita - x);
          ctx.fillRect(x, y - corpo * 0.98, w, corpo * 1.32);
          if (nome) {
            ctx.fillStyle = "#fff";
            ctx.fillText(nome, x + corpo * 0.3, y);
            ctx.fillStyle = "#111";
          }
          x += w;
          falta -= w;
        }
      } else {
        let resto = parte;
        while (resto) {
          const w = ctx.measureText(resto).width;
          if (x + w <= direita || !resto.trim()) {
            ctx.fillText(resto, x, y);
            x += w;
            break;
          }
          let cabe = "";
          if (x === margem) {
            // Palavra maior que a linha: corta onde couber.
            for (const c of resto) {
              if (cabe && ctx.measureText(cabe + c).width > direita - margem) break;
              cabe += c;
            }
            ctx.fillText(cabe, x, y);
          }
          resto = resto.slice(cabe.length);
          if (quebrar()) {
            yield pronta();
            abrir();
          }
        }
      }
    }
  }
  yield pronta();
}

/** PDF mínimo: uma imagem por página e nada mais. */
async function escreverPdf(paginas, andamento) {
  const partes = [];
  const posicoes = [];
  let tamanho = 0;
  const por = (parte) => {
    const bytes = typeof parte === "string" ? new TextEncoder().encode(parte) : parte;
    partes.push(bytes);
    tamanho += bytes.length;
  };
  const objeto = (n, ...conteudo) => {
    posicoes[n] = tamanho;
    por(`${n} 0 obj\n`);
    conteudo.forEach(por);
    por("\nendobj\n");
  };
  por("%PDF-1.4\n");
  const folhas = [];
  for await (const { tela, w, h } of paginas) {
    andamento(folhas.length + 1);
    const jpeg = new Uint8Array(await (await emJpeg(tela, 0.85)).arrayBuffer());
    const n = 3 + folhas.length * 3;
    const [lw, lh] = [w.toFixed(2), h.toFixed(2)];
    const desenho = `q ${lw} 0 0 ${lh} 0 0 cm /I Do Q`;
    objeto(n, `<</Type/Page/Parent 2 0 R/MediaBox[0 0 ${lw} ${lh}]/Resources<</XObject<</I ${n + 1} 0 R>>>>/Contents ${n + 2} 0 R>>`);
    objeto(
      n + 1,
      `<</Type/XObject/Subtype/Image/Width ${tela.width}/Height ${tela.height}/ColorSpace/DeviceRGB/BitsPerComponent 8/Filter/DCTDecode/Length ${jpeg.length}>>stream\n`,
      jpeg,
      "\nendstream",
    );
    objeto(n + 2, `<</Length ${desenho.length}>>stream\n${desenho}\nendstream`);
    folhas.push(`${n} 0 R`);
  }
  objeto(1, "<</Type/Catalog/Pages 2 0 R>>");
  objeto(2, `<</Type/Pages/Count ${folhas.length}/Kids[${folhas.join(" ")}]>>`);
  const tabela = tamanho;
  por(`xref\n0 ${posicoes.length}\n0000000000 65535 f \n`);
  for (const p of posicoes.slice(1)) por(`${String(p).padStart(10, "0")} 00000 n \n`);
  por(`trailer\n<</Size ${posicoes.length}/Root 1 0 R>>\nstartxref\n${tabela}\n%%EOF\n`);
  return new Blob(partes, { type: "application/pdf" });
}
