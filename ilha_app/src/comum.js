import { Widget, liga, recebe } from "../shim.js";
export const widget = Widget.self;
export const ROTULO = { dormindo: "Dormindo", idle: "Pronto", listening: "Ouvindo", thinking: "Pensando", speaking: "Falando", boot: "Iniciando", error: "Com problema", off: "Desligado" };
export const st = { estado: "off", nivel: 0, cor: "#d8b25a", modo: "", falas: [] };
let ws, espera = 800;
export function acao(a, arg) { if (ws && ws.readyState === 1) ws.send(JSON.stringify({ action: a, arg })); }
export function ligar(mudou, papel = "") {
  ws = new WebSocket("ws://127.0.0.1:8765/seelen/ws?s=" + __CHAVE__ + "&w=" + papel);
  liga(acao); ws.onopen = () => { espera = 800; };
  ws.onmessage = e => {
    const m = JSON.parse(e.data);
    if (m.type === "sys") { recebe(m); return; }
    if (m.type === "hello") { st.estado = m.state; st.cor = m.cor; st.modo = m.modo; }
    else if (m.type === "state") st.estado = m.state;
    else if (m.type === "leve") st.leve = m.v;
    else if (m.type === "level") { st.nivel = Math.min(1, m.v); return; }
    else if (m.type === "modo") { st.modo = m.nome; st.cor = m.cor; }
    else if (m.type === "add") { st.falas.push([m.who, m.text || ""]); st.falas = st.falas.slice(-6); }
    else if (m.type === "append" && st.falas.length) st.falas[st.falas.length - 1][1] = (st.falas[st.falas.length - 1][1] + m.text).slice(-900);
    mudou && mudou(m);
  };
  ws.onclose = () => { st.estado = "off"; st.nivel = 0; mudou && mudou({}); setTimeout(() => ligar(mudou, papel), espera); espera = Math.min(8000, espera * 1.6); };
}
// cor do modo escurecida até dar leitura sobre o branco
export function tinta(h) { const c = [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16)), l = .299 * c[0] + .587 * c[1] + .114 * c[2], k = Math.min(1, 92 / l); return c.map(v => Math.round(v * k)); }
// Esfera de partículas. visivel() evita desenhar o que não está na tela.
const luzes = new Map();
function luz(c) { // ponto pré-desenhado: bem mais leve que um arco por partícula
  const k = c.map(v => v >> 3 << 3).join(); let p = luzes.get(k);
  if (!p) { if (luzes.size > 90) luzes.clear(); p = document.createElement("canvas"); p.width = p.height = 32; const g = p.getContext("2d"), q = g.createRadialGradient(16, 16, 0, 16, 16, 16); q.addColorStop(0, `rgb(${k})`); q.addColorStop(.45, `rgb(${k})`); q.addColorStop(1, `rgba(${k},0)`); g.fillStyle = q; g.fillRect(0, 0, 32, 32); luzes.set(k, p); }
  return p;
}
export function esfera(cv, n = 420, visivel = () => true) {
  const g = cv.getContext("2d"), d = Math.min(2, devicePixelRatio || 1);
  let L = 0, R = 0;
  const tam = () => { const l = cv.clientWidth; if (l && l !== L) { L = l; R = L * .3; cv.width = cv.height = Math.round(L * d); g.setTransform(d, 0, 0, d, 0, 0); } };
  const P = new Float32Array(n * 4);
  for (let i = 0; i < n; i++) { const y = 1 - 2 * (i + .5) / n, r = Math.sqrt(1 - y * y), a = i * 2.39996; P.set([Math.cos(a) * r, y, Math.sin(a) * r, Math.random() * 6.28], i * 4); }
  let vivo = 0, nv = 0, pens = 0, giro = .3, rot = 0, ox = 0, oy = 0, ult = 0, cor = [216, 178, 90];
  
  function quadro(t) {
    if (document.hidden || !visivel()) { ult = t; setTimeout(() => requestAnimationFrame(quadro), 200); return; } // fora da tela: não gasta quadro
    requestAnimationFrame(quadro);
    if (st.leve && t - ult < 125) return; // jogo aberto: 8 qps
    if (t - ult < 30) return; // 30 qps bastam para a esfera
    const dorme = st.estado === "dormindo" || st.estado === "off", ativo = ["listening", "speaking", "thinking"].includes(st.estado);
    if (!ativo && vivo > .24 && t - ult < (dorme ? 90 : L < 60 && st.nivel < .03 ? 40 : 20)) return; // parada: 25 ou 60 qps; ativa: taxa do monitor
    tam(); if (!L) return;
    const dt = Math.min(.1, (t - ult) / 1000), e = v => 1 - Math.exp(-dt * v); ult = t;
    vivo += ((dorme ? .25 : 1) - vivo) * e(3); nv += (st.nivel - nv) * e(st.nivel > nv ? 22 : 7); pens += ((st.estado === "thinking") - pens) * e(5);
    let c = tinta(st.cor); if (st.estado === "listening") c = [30, 104, 235]; if (st.estado === "error") c = [214, 52, 44]; if (dorme) c = [150, 153, 160];
    const q = e(5); for (let i = 0; i < 3; i++) cor[i] += (c[i] - cor[i]) * q;
    giro += ((pens * 2.2 + (dorme ? .08 : .35) + nv * 1.2) - giro) * e(4); if (st.giro) { giro += st.giro; requestAnimationFrame(() => { st.giro = 0; }); } rot += dt * giro; const ol = st.olho || [0, 0]; ox += (ol[0] - ox) * e(7); oy += (ol[1] - oy) * e(7);
    const resp = 1 + Math.sin(t / (dorme ? 1900 : 1100)) * .03, C = cor.map(Math.round), pt = luz(C);
    g.clearRect(0, 0, L, L); g.globalAlpha = .16 * vivo + nv * .28; g.drawImage(pt, L * .04, L * .04, L * .92, L * .92);
    const sn = Math.sin(rot), cs = Math.cos(rot), inc = .38 + oy * .7, a = Math.sin(inc), b = Math.cos(inc), mx = ox * R * .24, my = oy * R * .2, base = R * resp * (.7 + .3 * vivo), esc = Math.max(L < 60 ? .72 : .8, L / 300) * (1 + nv * .6);
    for (let i = 0; i < n * 4; i += 4) {
      const x = P[i], y = P[i + 1], z = P[i + 2], f = P[i + 3], r = base * (1 + nv * .4 * Math.sin(f * 3 + t / 110) + pens * .08 * Math.sin(y * 7 + t / 170));
      const X = x * cs + z * sn, Z0 = z * cs - x * sn, Y = y * b - Z0 * a, p = (y * a + Z0 * b + 1.6) / 2.6, s = (1.1 + 3.1 * p) * esc;
      g.globalAlpha = Math.min(1, (.12 + .85 * p) * (.3 + .7 * vivo) * (1 + .5 * Math.max(0, X * ox + Y * oy))); g.drawImage(pt, L / 2 + X * r + mx * p - s / 2, L / 2 + Y * r + my * p - s / 2, s, s);
    }
  }
  requestAnimationFrame(quadro);
}
