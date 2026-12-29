import { ligar, acao, st, aberto, humor } from "./comum.js";
// Escritório vivo na área de trabalho, em pixel art (480x270, ampliado sem borrar).
// Cada agente tem sua sala; trabalhando ele senta e digita, livre ele vive a vida dele.
const W = 480, H = 270, $ = i => document.getElementById(i), tela = $("cena").getContext("2d");
// o fundo (piso, paredes, janelas) é pintado uma vez numa tela guardada; a cada quadro só o que se mexe
const guardado = Object.assign(document.createElement("canvas"), { width: W, height: H }), gf = guardado.getContext("2d");
let g = tela, noFundo = false, fundoHora = -1;
const TOPO = 14, CORR = [118, 142], FUNDO = 248; // faixa da barra de cima, corredor e espaço da dock
const ALT_SALA = CORR[0] - TOPO;
let COLS = 4, LARG = 118;
const LUGAR = { editor: 0, especialista: 1, jarvis: 2, prospector: 3, mago: 4 }; // 8 salas: 4 em cima, 4 embaixo
const COR = { jarvis: ["#e8c25e", "#a9842c"], editor: ["#ef7b52", "#b0492a"], especialista: ["#5d92ff", "#2f5fc4"], prospector: ["#56d494", "#2c9a62"], mago: ["#b28bff", "#7650c9"], "sexta-feira": ["#ff6fa8", "#c43f78"] };
const EXTRA = [["#5fd6e0", "#2a9aa6"], ["#f2e36b", "#b5a52c"], ["#9be15d", "#5f9a2a"], ["#ffb35c", "#c27a24"]];
const NOMES = { jarvis: "Jarvis", editor: "Editor", especialista: "Especialista", prospector: "Prospector", mago: "Mestre dos Magos", "sexta-feira": "Sexta-Feira" };

function sala(i) { const top = i < COLS, c = i % COLS; return { x: 2 + c * LARG + c * 1, y: top ? TOPO : CORR[1], w: LARG - 2, h: top ? ALT_SALA : FUNDO - CORR[1], top, i }; }
let SALAS = [];
function planta_baixa(n) { // n agentes + 2 vagas, em duas fileiras
  const total = Math.max(8, n + 2 + ((n + 2) % 2)); COLS = total / 2; LARG = Math.floor((W - 2) / COLS);
  if (typeof apaga_rotulos === "function" && rotulos) apaga_rotulos();
  SALAS = Array.from({ length: total }, (_, i) => sala(i));
}
planta_baixa(5);
const porta = s => ({ x: s.x + s.w / 2, y: s.top ? s.y + s.h - 3 : s.y + 3 });
const mesa = s => ({ x: s.x + s.w / 2, y: s.y + (s.top ? 40 : 46) }); // centro da mesa
const cadeira = s => ({ x: mesa(s).x, y: mesa(s).y + 25 });
const yc = (CORR[0] + CORR[1]) / 2 + 3;
const CANTOS = { cafe: { x: 70, y: yc }, agua: { x: 170, y: yc }, fliper: { x: 300, y: yc }, sofa: { x: 410, y: yc } }; // em pixels da cena

// ---------- desenho básico ----------
const r = (x, y, w, h, c) => { g.fillStyle = c; g.fillRect(Math.round(x), Math.round(y), Math.round(w), Math.round(h)); };
function sombra(x, y, w) { g.fillStyle = "rgba(0,0,0,.22)"; g.fillRect(Math.round(x - w / 2), Math.round(y), w, 2); }
function planta(x, y, t = 0, alta = false) {
  r(x - 4, y - 6, 8, 6, "#8b5a3c"); r(x - 4, y - 6, 8, 1, "#a66f4c"); sombra(x, y, 10);
  const h = alta ? 14 : 9, b = Math.sin(t / 30) > .7 ? 1 : 0;
  r(x - 1, y - 6 - h, 2, h, "#2f7a3e"); r(x - 6 + b, y - 10 - h / 2, 5, 4, "#4fb35e"); r(x + 1 - b, y - 13 - h / 2, 5, 4, "#3e9c4e"); r(x - 3, y - 9 - h, 6, 4, "#5cc46b"); r(x - 2, y - 9 - h, 2, 1, "#8fe39a");
}
function janela(x, y, w, hora) {
  if (!noFundo) return;
  const dia = hora >= 7 && hora < 18, tarde = hora >= 18 && hora < 20;
  r(x - 1, y - 1, w + 2, 12, "#3b3025"); r(x, y, w, 10, dia ? "#8fd0ff" : tarde ? "#f29a6b" : "#1b2346");
  if (!dia && !tarde) { r(x + 3, y + 2, 1, 1, "#fff"); r(x + w - 6, y + 4, 1, 1, "#cfd8ff"); } else r(x + w - 8, y + 2, 4, 3, dia ? "#fff" : "#ffd08a");
  r(x + w / 2, y, 1, 10, "#3b3025"); r(x, y + 5, w, 1, "#3b3025");
}
function piso(s, cor1, cor2) { if (!noFundo) return; for (let i = 0; i < s.w; i += 6) for (let j = 0; j < s.h; j += 6) r(s.x + i, s.y + j, 6, 6, ((i + j) / 6) % 2 ? cor1 : cor2); }
function paredes(s, faixa) {
  if (!noFundo) return;
  r(s.x, s.y, s.w, s.top ? 14 : 3, "#e9dcc3"); if (s.top) { r(s.x, s.y + 12, s.w, 2, "#c9b896"); r(s.x, s.y, s.w, 2, faixa); }
  else r(s.x, s.y, s.w, 2, faixa);
  r(s.x - 1, s.y, 1, s.h, "#2a2119"); r(s.x + s.w, s.y, 1, s.h, "#2a2119");
  const p = porta(s); r(p.x - 7, s.top ? s.y + s.h - 1 : s.y, 14, 1, "#b89466");
}
function mesaPC(s, ligado, cor, t) {
  const m = mesa(s);
  r(m.x - 17, m.y, 34, 8, "#a06a3f"); r(m.x - 17, m.y, 34, 2, "#c4885a"); r(m.x - 16, m.y + 8, 2, 6, "#6e4528"); r(m.x + 14, m.y + 8, 2, 6, "#6e4528"); sombra(m.x, m.y + 14, 30);
  r(m.x - 8, m.y - 10, 16, 11, "#1b1c22"); r(m.x - 7, m.y - 9, 14, 8, ligado ? (t % 16 < 8 ? cor : "#e7f3ff") : "#28313f");
  if (ligado) for (let i = 0; i < 3; i++) r(m.x - 6, m.y - 8 + i * 2, 3 + (t * 3 + i * 5) % 9, 1, "#0d0e12");
  r(m.x - 2, m.y + 1, 4, 1, "#1b1c22"); r(m.x + 9, m.y + 2, 5, 3, "#e9e4d8"); r(m.x - 14, m.y + 2, 3, 4, "#fafafa"); r(m.x - 14, m.y + 1, 3, 1, "#c9a26b"); // teclado e caneca
  const c = cadeira(s); r(c.x - 6, c.y - 6, 12, 7, "#2a2d36"); r(c.x - 6, c.y - 6, 12, 2, "#3a3e4a"); r(c.x - 1, c.y + 1, 2, 2, "#1b1c22");
}
// ---------- decoração de cada sala ----------
const DECOR = {
  editor(s, t) { // estúdio: mesa de DJ, caixas de som, pôster
    piso(s, "#2e2a3a", "#332f40"); paredes(s, COR.editor[0]); janela(s.x + 8, s.y + 2, 22, hora);
    r(s.x + s.w - 34, s.y + 58, 26, 8, "#1f2129"); r(s.x + s.w - 31, s.y + 59, 7, 5, "#3a3d4a"); r(s.x + s.w - 17, s.y + 59, 7, 5, "#3a3d4a");
    r(s.x + s.w - 30, s.y + 60, 5, 3, t % 20 < 10 ? "#ef7b52" : "#ffd08a"); r(s.x + s.w - 16, s.y + 60, 5, 3, t % 14 < 7 ? "#5d92ff" : "#ef7b52");
    for (const x of [s.x + 6, s.x + s.w - 12]) { r(x, s.y + 70, 7, 14, "#15161b"); r(x + 2, s.y + 73, 3, 3, "#3b3e48"); r(x + 1, s.y + 78, 5, 5, "#2b2d35"); }
    r(s.x + s.w - 30, s.y + 2, 18, 10, "#ef7b52"); r(s.x + s.w - 27, s.y + 4, 12, 2, "#fff"); planta(s.x + 14, s.y + s.h - 6, t, true);
  },
  especialista(s, t) { // biblioteca: estantes, quadro branco
    piso(s, "#c9b48c", "#c2ac82"); paredes(s, COR.especialista[0]); janela(s.x + s.w - 30, s.y + 2, 22, hora);
    for (const x of [s.x + 4, s.x + s.w - 16]) { r(x, s.y + 16, 12, 28, "#7a5032"); for (let j = 0; j < 3; j++) for (let k = 0; k < 4; k++) r(x + 1 + k * 3, s.y + 18 + j * 9, 2, 6, ["#5d92ff", "#ef7b52", "#56d494", "#e8c25e"][(j + k) % 4]); }
    r(s.x + 8, s.y + 2, 30, 10, "#f5f5f0"); r(s.x + 10, s.y + 4, 14, 1, "#5d92ff"); r(s.x + 10, s.y + 7, 20, 1, "#2a2a2a");
    r(s.x + 8, s.y + 72, 24, 8, "#d14d4d"); r(s.x + 8, s.y + 70, 24, 3, "#e46a6a"); planta(s.x + s.w - 10, s.y + s.h - 6, t);
  },
  jarvis(s, t) { // recepção: balcão, servidores piscando, logo
    piso(s, "#3a3427", "#403a2c"); paredes(s, COR.jarvis[0]);
    for (let k = 0; k < 2; k++) { const x = s.x + 6 + k * 12; r(x, s.y + 16, 10, 30, "#1a1c22"); for (let j = 0; j < 6; j++) r(x + 2, s.y + 19 + j * 4, 2, 1, (t + j * 3 + k * 5) % 12 < 6 ? "#4fd18b" : "#e8c25e"); }
    r(s.x + s.w / 2 - 6, s.y + 3, 12, 8, "#1a1c22"); r(s.x + s.w / 2 - 3, s.y + 5, 6, 4, t % 40 < 20 ? "#e8c25e" : "#f6dd8d");
    r(s.x + s.w - 18, s.y + 24, 7, 14, "#9fd4ff"); r(s.x + s.w - 19, s.y + 38, 9, 5, "#d5dbe3"); r(s.x + s.w - 17, s.y + 26, 5, 4, "#c7e7ff");
    planta(s.x + s.w - 10, s.y + s.h - 6, t, true); planta(s.x + 10, s.y + s.h - 6, t);
  },
  prospector(s, t) { // central de clientes: mapa com alfinetes, telefone, gráfico
    piso(s, "#b9c7b0", "#b1bfa8"); paredes(s, COR.prospector[0]); janela(s.x + 8, s.y + 2, 22, hora);
    r(s.x + s.w - 40, s.y + 2, 32, 10, "#d8e6c8"); for (const [a, b, c] of [[6, 3, "#d14d4d"], [14, 6, "#ef7b52"], [22, 4, "#d14d4d"], [27, 7, "#e8c25e"]]) r(s.x + s.w - 40 + a, s.y + 2 + b, 2, 2, t % 30 < 15 && c === "#d14d4d" ? "#ff8a8a" : c);
    r(s.x + 6, s.y + 20, 16, 12, "#f5f5f0"); for (let k = 0; k < 4; k++) r(s.x + 8 + k * 3, s.y + 30 - (k + 1) * 2, 2, (k + 1) * 2, "#56d494");
    planta(s.x + 10, s.y + s.h - 6, t, true); planta(s.x + s.w - 10, s.y + s.h - 6, t);
  },
  mago(s, t) { // torre do mago: tapete, bola de cristal, estrelas
    piso(s, "#2a2340", "#2f2747"); paredes(s, COR.mago[0]);
    for (let k = 0; k < 9; k++) { const x = s.x + 8 + (k * 37) % (s.w - 16), y = s.y + 8 + (k * 23) % 16; r(x, y, 1, 1, (t + k * 7) % 24 < 12 ? "#fff" : "#b28bff"); }
    r(s.x + s.w / 2 - 22, s.y + 70, 44, 14, "#4b2e7a"); r(s.x + s.w / 2 - 20, s.y + 72, 40, 10, "#5e3a96");
    r(s.x + 10, s.y + 30, 10, 6, "#6e4528"); r(s.x + 11, s.y + 22, 8, 8, "#9fd4ff"); r(s.x + 12 + (t % 30 < 15 ? 1 : 3), s.y + 24, 3, 3, "#e9f5ff");
    planta(s.x + s.w - 10, s.y + s.h - 6, t, true);
  },
  "sexta-feira"(s, t) { // carreira: mural de vagas, maleta, diplomas
    piso(s, "#e7d8c9", "#e0d0bf"); paredes(s, COR["sexta-feira"][0]); janela(s.x + s.w - 30, s.y + 2, 22, hora);
    r(s.x + 6, s.y + 2, 34, 11, "#b98d5b"); for (const [a, b, c] of [[2, 2, "#fafafa"], [10, 1, "#fff6c8"], [18, 3, "#fafafa"], [26, 2, "#dff0ff"]]) { r(s.x + 6 + a, s.y + 2 + b, 6, 7, c); r(s.x + 8 + a, s.y + 2 + b, 2, 1, "#d14d4d"); }
    r(s.x + 8, s.y + 74, 12, 8, "#6e4528"); r(s.x + 11, s.y + 72, 6, 2, "#4a2e1a");
    for (let k = 0; k < 2; k++) { r(s.x + s.w - 18, s.y + 20 + k * 9, 10, 7, "#f5f1e6"); r(s.x + s.w - 17, s.y + 21 + k * 9, 8, 5, k ? "#5d92ff" : "#ff8f6b"); }
    planta(s.x + 12, s.y + s.h - 6, t, true); planta(s.x + s.w - 10, s.y + s.h - 6, t);
  },
  generica(s, t, c) { // qualquer skill nova: sala clara com a cor do agente
    piso(s, "#d9d4c7", "#d1cbbd"); paredes(s, c[0]); janela(s.x + 8, s.y + 2, 22, hora);
    r(s.x + s.w - 30, s.y + 2, 20, 10, c[0]); r(s.x + s.w - 27, s.y + 5, 14, 2, "#fff");
    r(s.x + 6, s.y + 20, 12, 26, "#7a5032"); for (let j = 0; j < 3; j++) r(s.x + 7, s.y + 22 + j * 8, 10, 5, j % 2 ? c[1] : c[0]);
    planta(s.x + 12, s.y + s.h - 6, t, true); planta(s.x + s.w - 10, s.y + s.h - 6, t);
  },
  vaga(s, t) { // sala vazia esperando uma nova skill
    piso(s, "#9a9384", "#928b7c"); paredes(s, "#6b6d75");
    for (const [x, y] of [[20, 26], [30, 30], [s.w - 30, 60]]) { r(s.x + x, s.y + y, 12, 10, "#b98d5b"); r(s.x + x, s.y + y, 12, 2, "#d1a774"); r(s.x + x + 5, s.y + y, 2, 10, "#a37a4a"); }
    for (const x of [s.w / 2 - 12, s.w / 2 + 8]) { r(s.x + x, s.y + 60, 6, 8, "#ef7b2c"); r(s.x + x + 1, s.y + 62, 4, 2, "#fff"); }
  },
};
function obra(s, a, t) { // andaime e barra de progresso enquanto a sala nova é montada
  const p = Math.min(1, 1 - (a.obra - performance.now()) / 14000), x = s.x + 10, y = s.y + 18;
  r(x, y, 2, 30, "#c9a26b"); r(x + 24, y, 2, 30, "#c9a26b"); for (let k = 0; k < 3; k++) r(x, y + k * 10, 26, 2, "#e0b77c");
  r(s.x + s.w / 2 - 25, s.y + s.h - 18, 50, 5, "#3b3d45"); r(s.x + s.w / 2 - 24, s.y + s.h - 17, 48 * p, 3, a.cor[0]);
  if (t % 8 < 4) r(s.x + s.w / 2 - 25 + 50 * p, s.y + s.h - 19, 2, 2, "#fff");
}
function corredor(t) {
  if (noFundo) for (let i = 0; i < W; i += 8) r(i, CORR[0], 8, CORR[1] - CORR[0], (i / 8) % 2 ? "#d9cdb4" : "#d2c5aa");
  if (noFundo) { r(0, CORR[0], W, 1, "#2a2119"); r(0, CORR[1] - 1, W, 1, "#2a2119"); }
  const c = CANTOS; // café, bebedouro, fliperama, sofá
  r(c.cafe.x - 6, CORR[0] + 2, 12, 12, "#2b2d35"); r(c.cafe.x - 4, CORR[0] + 4, 8, 3, "#e8c25e"); r(c.cafe.x - 2, CORR[0] + 9, 4, 3, "#fafafa");
  r(c.agua.x - 4, CORR[0] + 1, 8, 9, "#9fd4ff"); r(c.agua.x - 5, CORR[0] + 10, 10, 5, "#d5dbe3");
  r(c.fliper.x - 6, CORR[0] + 1, 12, 15, "#3b2a7a"); r(c.fliper.x - 4, CORR[0] + 3, 8, 6, ["#ef7b52", "#5d92ff", "#56d494", "#e8c25e"][Math.floor(t / 6) % 4]); r(c.fliper.x - 3, CORR[0] + 11, 2, 2, "#d14d4d");
  r(c.sofa.x - 14, CORR[0] + 5, 28, 8, "#5d6b8a"); r(c.sofa.x - 14, CORR[0] + 3, 28, 4, "#6e7ea0");
  for (let x = 20; x < W; x += 110) planta(x, CORR[1] - 2, t);
}
// ---------- os robôs ----------
const ACESS = {
  jarvis(x, y, c, t) { r(x - 1, y - 21, 2, 3, c[1]); r(x - 1, y - 22, 2, 1, t % 20 < 10 ? "#fff6c8" : c[0]); },
  editor(x, y, c) { r(x - 6, y - 17, 12, 1, "#d14d4d"); r(x - 7, y - 16, 2, 4, "#2b2b2b"); r(x + 5, y - 16, 2, 4, "#2b2b2b"); },
  especialista(x, y) { r(x - 4, y - 14, 3, 2, "#111"); r(x + 1, y - 14, 3, 2, "#111"); r(x - 1, y - 14, 2, 1, "#111"); },
  prospector(x, y, c) { r(x - 5, y - 19, 10, 3, c[1]); r(x + 3, y - 17, 4, 1, c[1]); },
  "sexta-feira"(x, y, c) { r(x - 7, y - 19, 3, 3, "#d14d4d"); r(x + 4, y - 19, 3, 3, "#d14d4d"); r(x - 4, y - 18, 8, 1, "#d14d4d"); },
  mago(x, y, c, t) { r(x - 6, y - 18, 12, 2, "#4b2e7a"); r(x - 4, y - 21, 8, 3, "#5e3a96"); r(x - 2, y - 24, 4, 3, "#5e3a96"); r(x - 1, y - 26, 2, 2, "#5e3a96"); r(x, y - 21, 1, 1, t % 16 < 8 ? "#fff" : "#e8c25e"); },
};
function robo(a, t) {
  const c = a.cor, x = Math.round(a.x), y = Math.round(a.y), andando = a.path.length > 0, perna = andando ? Math.floor(t / 3) % 2 : 0;
  const sentado = a.pose === "sentado" || a.pose === "dorme", dorme = a.pose === "dorme", costas = a.pose === "sentado";
  const by = sentado ? 2 : 0, pulo = a.pose === "danca" ? (t % 8 < 4 ? -2 : 0) : 0, yy = y + pulo;
  sombra(x, y, 10);
  if (!sentado) { r(x - 4, yy - 4, 3, 4 - perna, "#2b2d35"); r(x + 1, yy - 4, 3, 3 + perna, "#2b2d35"); }
  r(x - 5, yy - 11 + by, 10, 8, "#141519"); r(x - 4, yy - 10 + by, 8, 7, c[0]); r(x - 4, yy - 5 + by, 8, 2, c[1]); r(x - 2, yy - 9 + by, 4, 2, "rgba(255,255,255,.35)");
  const cab = dorme ? 2 : 0; // cabeça
  r(x - 6, yy - 19 + by + cab, 12, 9, "#141519"); r(x - 5, yy - 18 + by + cab, 10, 7, c[0]); r(x - 5, yy - 12 + by + cab, 10, 1, c[1]);
  if (!costas) {
    r(x - 4, yy - 16 + by + cab, 8, 4, "#101116"); const pisca = t % 70 < 3 || dorme;
    r(x - 3, yy - 15 + by + cab, 2, pisca ? 1 : 2, "#9ff3ff"); r(x + 1, yy - 15 + by + cab, 2, pisca ? 1 : 2, "#9ff3ff");
    if (a.pose === "feliz" || a.pose === "danca") r(x - 2, yy - 13 + by + cab, 4, 1, "#9ff3ff");
  } else r(x - 4, yy - 16 + by, 8, 3, c[1]);
  const braco = a.pose === "alonga" ? -7 : a.pose === "sentado" ? (t % 4 < 2 ? -1 : 0) : 0; // braços
  r(x - 7, yy - 10 + by + braco, 2, 5, c[1]); r(x + 5, yy - 10 + by + (a.pose === "sentado" ? -braco - 1 : braco), 2, 5, c[1]);
  (ACESS[a.id] || (() => {}))(x, yy + by + cab, c, t);
  const it = a.item; // o que está segurando
  if (it === "cafe") { r(x + 6, yy - 9, 3, 3, "#fafafa"); if (t % 12 < 6) r(x + 7, yy - 12, 1, 2, "rgba(255,255,255,.6)"); }
  if (it === "livro") { r(x - 3, yy - 9, 6, 4, "#d14d4d"); r(x - 3, yy - 9, 6, 1, "#f2e9d8"); }
  if (it === "agua") r(x + 6, yy - 9, 2, 3, "#9fd4ff");
  if (it === "regador") { r(x + 6, yy - 9, 4, 3, "#5d92ff"); if (t % 6 < 3) r(x + 11, yy - 6, 1, 2, "#9fd4ff"); }
  if (it === "fone") r(x + 6, yy - 15, 2, 4, "#1b1c22");
  if (dorme && t % 48 < 36) { const z = Math.floor((t % 48) / 12); r(x + 6 + z * 2, yy - 20 - z * 3, 2, 1, "#fff"); r(x + 7 + z * 2, yy - 21 - z * 3, 1, 1, "#fff"); }
  if (a.pose === "danca" && t % 10 < 6) { r(x - 9, yy - 22 - (t % 10), 2, 3, "#ef7b52"); r(x - 8, yy - 23 - (t % 10), 3, 1, "#ef7b52"); }
  if (a.pose === "constroi") { const bate = t % 6 < 3; r(x + 6, yy - 13 + (bate ? 0 : 3), 2, 6, "#6e4528"); r(x + 5, yy - 14 + (bate ? 0 : 3), 5, 3, "#9aa0ab"); if (!bate) { r(x + 11, yy - 6, 1, 1, "#ffd08a"); r(x + 13, yy - 8, 1, 1, "#fff"); r(x + 12, yy - 4, 1, 1, "#ffd08a"); } }
  if (a.pose === "magia") for (let k = 0; k < 5; k++) { const ang = t / 6 + k * 1.26; r(x + Math.cos(ang) * 9, yy - 12 + Math.sin(ang) * 6, 1, 1, k % 2 ? "#fff" : "#e8c25e"); }
}
// ---------- vida dos agentes ----------
let iniciou = false, coberto = false, hora = new Date().getHours(), agentes = [], vivos = {}, feitas = [], t = 0;
const sorteia = l => l[Math.floor(Math.random() * l.length)];
const salaDe = a => SALAS[a.sala];
function dentro(p) { return SALAS.find(s => p.x >= s.x && p.x <= s.x + s.w && p.y >= s.y && p.y <= s.y + s.h); }
function rota(a, alvo) {
  const de = dentro(a), para = dentro(alvo), pts = [];
  if (de && de === para) return [alvo];
  const y = yc + (a.faixa || 0), dx = (a.faixa || 0) * 1.5;
  if (de) { const p = porta(de); pts.push({ x: p.x + dx, y: p.y }, { x: p.x + dx, y }); }
  if (para) { const p = porta(para); pts.push({ x: p.x + dx, y }, { x: p.x + dx, y: p.y }); }
  pts.push(alvo); return pts;
}
function ATIVIDADES(a) {
  const s = salaDe(a), m = mesa(s), lista = [
    ["dorme", cadeira(s), 7, 14, "dorme"], ["cafe", { x: CANTOS.cafe.x + (Math.random() * 10 - 5), y: yc + 2 }, 4, 9, "feliz", "cafe"],
    ["agua", { x: CANTOS.agua.x, y: yc + 2 }, 3, 7, "feliz", "agua"], ["fliper", { x: CANTOS.fliper.x, y: yc + 3 }, 6, 12, "feliz"],
    ["sofa", { x: CANTOS.sofa.x + (Math.random() * 16 - 8), y: yc + 1 }, 6, 12, "feliz", "livro"],
    ["planta", { x: s.x + 18, y: s.y + s.h - 8 }, 3, 6, "feliz", "regador"], ["alonga", { x: m.x + 22, y: m.y + 30 }, 3, 5, "alonga"],
    ["passeia", { x: s.x + 12 + Math.random() * (s.w - 24), y: s.y + 20 + Math.random() * (s.h - 30) }, 2, 5, "feliz"],
  ];
  if (a.id === "editor") lista.push(["danca", { x: s.x + s.w - 22, y: s.y + 76 }, 6, 12, "danca"], ["danca", { x: s.x + s.w - 22, y: s.y + 76 }, 6, 12, "danca"]);
  if (a.id === "mago") lista.push(["magia", { x: s.x + 16, y: s.y + 44 }, 5, 10, "magia"], ["magia", { x: s.x + s.w / 2, y: s.y + 80 }, 5, 10, "magia"]);
  if (a.id === "prospector") lista.push(["telefone", { x: s.x + 16, y: s.y + 44 }, 4, 9, "feliz", "fone"]);
  if (a.id === "especialista") lista.push(["ler", { x: s.x + 20, y: s.y + 82 }, 6, 12, "feliz", "livro"]);
  if (a.id === "jarvis") lista.push(["ronda", { x: 20 + Math.random() * 440, y: yc + 1 }, 2, 4, "feliz"]);
  return lista;
}
const FALAS = { cafe: ["Café é combustível", "Mais um cafezinho"], fliper: ["Recorde!", "Só mais uma"], dorme: [], planta: ["Cresce, plantinha"], danca: ["♪ ♫"], magia: ["Abracadabra"], telefone: ["Alô, tudo bem?"], ler: ["Hmm, interessante"], sofa: ["Pausa merecida"], agua: ["Hidratação em dia"] };
function ocupado(a, p) { // alguém já está ou vai estar perto deste ponto
  return Object.values(vivos).some(o => o !== a && Math.hypot((o.path.length ? o.path.at(-1).x : o.x) - p.x, (o.path.length ? o.path.at(-1).y : o.y) - p.y) < 13);
}
function decide(a) {
  if (a.reuniao) { // reunião: todos do grupo no sofá do corredor, lado a lado
    const grupo = Object.values(vivos).filter(o => o.reuniao === a.reuniao).sort((x, y) => x.sala - y.sala), i = grupo.indexOf(a);
    a.path = rota(a, { x: CANTOS.sofa.x - 12 + i * 14, y: yc + 1 }); a.fim = Infinity; a.depois = { pose: "feliz", item: null }; return;
  }
  if (a.obra && !a.trab) return; // montando a sala: só sai quando acabar
  if (a.trab) { const c = cadeira(salaDe(a)); a.path = rota(a, c); a.fim = Infinity; a.depois = { pose: "sentado", item: null }; return; }
  let [nome, alvo, min, max, pose, item] = sorteia(ATIVIDADES(a));
  for (let k = 0; k < 6 && ocupado(a, alvo); k++) alvo = { x: alvo.x + (k % 2 ? -1 : 1) * (14 + 7 * k), y: alvo.y };
  if (ocupado(a, alvo)) { [nome, alvo, min, max, pose, item] = ["passeia", cadeira(salaDe(a)), 3, 6, "feliz"]; alvo = { x: alvo.x + 18, y: alvo.y + 6 }; }
  a.path = rota(a, alvo); a.fim = 0; a.dur = (min + Math.random() * (max - min)) * 1000; a.depois = { pose, item: item || null, nome };
  if (Math.random() < .25 && FALAS[nome]?.length) a.fala = sorteia(FALAS[nome]);
}
function anda(a, dt) {
  if (a.path.length) {
    const p = a.path[0], dx = p.x - a.x, dy = p.y - a.y, d = Math.hypot(dx, dy), v = (a.trab ? 34 : 22) * dt;
    a.pose = "anda"; a.item = a.item === "regador" ? null : a.item;
    if (d <= v) { a.x = p.x; a.y = p.y; a.path.shift(); if (!a.path.length) { a.pose = a.depois.pose; a.item = a.depois.item; a.fim = performance.now() + (a.dur || 0); a.mostraFala = a.fala; a.fala = null; } }
    else { a.x += dx / d * v; a.y += dy / d * v; }
  } else if (a.obra) { if (performance.now() > a.obra) { a.obra = 0; a.pose = "feliz"; a.mostraFala = "Sala pronta!"; a.fim = performance.now() + 2500; } }
  else if (!a.trab && !a.reuniao && performance.now() > a.fim) { a.mostraFala = null; decide(a); }
}
function sincroniza() {
  if (SALAS.length < agentes.length + 2) { planta_baixa(agentes.length); for (const a of Object.values(vivos)) { const c = cadeira(SALAS[a.sala]); a.x = c.x; a.y = c.y; a.path = []; } }
  let extra = 5;
  for (const ag of agentes) {
    const id = ag.id, s = id in LUGAR ? LUGAR[id] : extra++;
    if (s >= SALAS.length) continue;
    let a = vivos[id];
    if (!a) {
      const sl = SALAS[s], c = cadeira(sl), nova = ag.novo || (iniciou && !(id in LUGAR));
      a = vivos[id] = { id, trab: ag.estado === "trabalhando", sala: s, cor: COR[id] || EXTRA[(s - 5) % EXTRA.length], x: c.x, y: c.y, path: [], pose: "sentado", fim: 0, faixa: [-6, -3, 0, 3, 6, -5, 5, 1, -2, 2][s % 10] };
      if (nova) { const p = porta(sl); Object.assign(a, { x: p.x, y: p.y, obra: performance.now() + 14000, pose: "constroi", fala: null }); a.path = [{ x: sl.x + sl.w / 2 - 14, y: sl.y + sl.h / 2 + 8 }]; a.depois = { pose: "constroi", item: null }; a.mostraFala = "Montando minha sala..."; a.fim = a.obra; }
    }
    const trab = ag.estado === "trabalhando", reu = ag.reuniao || "";
    if (trab !== a.trab || reu !== (a.reuniao || "")) { a.trab = trab; a.reuniao = reu; a.com = ag.com; a.mostraFala = null; decide(a); }
    a.tarefa = ag.tarefa; a.faz = ag.faz; a.nome = ag.nome; a.desde = ag.desde; a.mudo = ag.mudo;
  }
}
// "No terminal há 4 min: render" (a partir de 2 min) ou "Sem sinal há 35 min: render"
const minutos = s => { const m = Math.floor((Date.now() / 1000 - s) / 60); return m < 60 ? m + " min" : Math.floor(m / 60) + " h" + (m % 60 ? " " + m % 60 : ""); };
function trabalho(a) {
  const faz = a.faz ? a.faz[0].toUpperCase() + a.faz.slice(1) : "Trabalhando", fim = a.tarefa ? ": " + a.tarefa : "";
  if (a.mudo) return "Sem sinal há " + minutos(a.mudo) + fim;
  return faz + (a.desde && Date.now() / 1000 - a.desde >= 120 ? " há " + minutos(a.desde) : "") + fim;
}
// ---------- quadro ----------
let ult = performance.now();
function quadro() {
  const agora = performance.now(), dt = Math.min(.2, (agora - ult) / 1000); ult = agora; t++;
  if (t % 600 === 0) hora = new Date().getHours();
  for (const a of Object.values(vivos)) anda(a, dt);
  const v = Object.values(vivos);
  for (const a of v) for (const o of v) if (a !== o && !a.path.length && !o.path.length && !a.trab && Math.abs(a.x - o.x) < 11 && Math.abs(a.y - o.y) < 6) a.x += a.x < o.x || (a.x === o.x && a.sala < o.sala) ? -0.6 : 0.6;
  const usadas = new Set(Object.values(vivos).filter(a => !a.obra).map(a => a.sala)), chave = hora + "|" + SALAS.length + "|" + [...usadas].join();
  if (chave !== fundoHora) { // monta o fundo de novo só quando muda a hora ou as salas ocupadas
    fundoHora = chave; g = gf; noFundo = true; r(0, 0, W, H, "#0d0f14"); salas(usadas); corredor(t); noFundo = false; g = tela;
  }
  g.drawImage(guardado, 0, 0); salas(usadas);
  corredor(t);
  Object.values(vivos).sort((a, b) => a.y - b.y).forEach(a => robo(a, t));
  if (hora >= 19 || hora < 6) { g.fillStyle = "rgba(10,14,40,.28)"; g.fillRect(0, 0, W, H); }
  textos();
}
function salas(usadas) {
  SALAS.forEach((s, i) => {
    const a = Object.values(vivos).find(v => v.sala === i);
    if (!a || a.obra) { DECOR.vaga(s, t); if (a?.obra) obra(s, a, t); return; }
    (DECOR[a.id] || ((s2, t2) => DECOR.generica(s2, t2, a.cor)))(s, t); mesaPC(s, !!a.trab, a.cor[0], t);
  });
}
var rotulos = new Map(), baloes = new Map();
function apaga_rotulos() { for (const d of rotulos.values()) d.remove(); rotulos.clear(); }
function textos() {
  const ex = $("esc").clientWidth / W, ey = $("esc").clientHeight / H;
const APELIDO = { "mestre dos magos": "Mago", "olho de designer": "Olho", "brand illustration systems": "Ilustrador", "svg creator": "SVG" };
const curto = t => APELIDO[t.toLowerCase()] || (t.length <= 13 ? t : t.split(/[\s-]+/).length > 1 ? t.split(/[\s-]+/).slice(0, 2).join(" ").slice(0, 13) : t.slice(0, 12) + "…"); // nome que cabe na plaquinha
  SALAS.forEach((s, i) => {
    const a = Object.values(vivos).find(v => v.sala === i), k = a ? (a.trab ? "1" : "0") + (a.obra ? "o" : "") + (a.nome || NOMES[a.id] || a.id) : "vaga";
    let d = rotulos.get(i);
    if (!d || d.k !== k) {
      d?.remove(); d = document.createElement("div"); d.k = k; d.className = "rot" + (a?.trab ? " on" : "") + (a ? "" : " vaga");
      if (a) { const n = document.createElement("span"); n.textContent = curto(a.nome || NOMES[a.id] || a.id) + (a.obra ? " (chegando)" : ""); d.append(document.createElement("i"), n); } else d.textContent = "Vaga: nova skill";
      d.style.left = (s.x + s.w / 2) * ex + "px"; d.style.top = (a ? s.y + s.h - 12 : s.y + s.h / 2 - 22) * ey + "px";
      rotulos.set(i, d); $("rotulos").append(d);
    }
  });
  for (const a of Object.values(vivos)) {
    const txt = a.reuniao && !a.path.length ? "Reunião com " + (a.com || "a equipe") : a.trab && !a.path.length ? trabalho(a) : a.mostraFala;
    let b = baloes.get(a.id);
    if (!txt) { if (b) { b.remove(); baloes.delete(a.id); } continue; }
    if (!b) { b = document.createElement("div"); baloes.set(a.id, b); $("baloes").append(b); }
    const cls = "bal" + (a.trab ? "" : " leve"); if (b.className !== cls) b.className = cls; if (b.textContent !== txt) { b.textContent = txt; b.meio = b.offsetWidth / 2; }
    b.style.transform = `translate(${Math.round(Math.max(b.meio + 2, Math.min($("esc").clientWidth - b.meio - 2, a.x * ex)))}px,${Math.round((a.y - 26) * ey)}px) translate(-50%,-100%)`;
  }
}
addEventListener("resize", apaga_rotulos);
function tv(liga) { // TV antiga: some quando coberto e acende ao voltar
  const e = $("esc"); e.classList.remove("liga");
  if (!liga) { e.classList.add("desligada"); return; }
  quadro(); e.classList.remove("desligada"); void e.offsetWidth; e.classList.add("liga");
}
function painel() {
  const n = agentes.filter(a => a.estado === "trabalhando" && a.id !== "jarvis").length;
  const reun = new Set(agentes.filter(a => a.reuniao).map(a => a.reuniao)).size;
  $("pil-txt").textContent = reun ? `${reun} reunião${reun > 1 ? "ões" : ""}` : n ? `${n} trabalhando` : "todos na mesa";
  $("ilha").dataset.estado = reun ? "reuniao" : n ? "ativo" : "livre";
  humor($("ilha").dataset.estado);
  $("resumo").textContent = n ? `${n} ${n > 1 ? "agentes trabalhando" : "agente trabalhando"}` : "Todos na mesa, cuidando da vida";
  $("feitas").replaceChildren(...(feitas.length ? feitas.slice(-4).reverse().map(f => { const li = document.createElement("li"), b = document.createElement("b"); b.textContent = f.ag; li.append(f.hora + " ", b, " " + f.tarefa); return li; }) : [Object.assign(document.createElement("li"), { textContent: "Nada feito ainda hoje." })]));
}
ligar(m => {
  if (m.type === "hello") acao("agentes");
  if (m.type === "agentes") { agentes = m.v; feitas = m.feitas || []; sincroniza(); iniciou = true; painel(); }
  const j = vivos.jarvis; if (j) { const on = ["thinking", "speaking", "listening"].includes(st.estado); if (on !== !!j.trab) { j.trab = on; j.faz = { thinking: "pensando", speaking: "falando", listening: "ouvindo" }[st.estado]; decide(j); } }
}, "mini");
painel();
setInterval(() => { if (aberto()) quadro(); else { const agora = performance.now(), dt = Math.min(.2, (agora - ult) / 1000); ult = agora; for (const a of Object.values(vivos)) anda(a, dt); } }, 1000 / 10);
