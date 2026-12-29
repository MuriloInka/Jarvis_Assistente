import { invoke, SeelenCommand, SeelenEvent, subscribe, convertFileSrc } from "../shim.js";
import { widget, ligar, acao, esfera, tinta, st, ROTULO } from "./comum.js";
import { recebeEscritorio, mostraEscritorio, trabalhando } from "./escritorio.js";

const $ = i => document.getElementById(i), raiz = $("ilha");
// fechada é só um risco na borda; o mouse nela abre a ilha inteira
const TAM = { fechada: [112, 5, 3], midia: [236, 36, 18], falando: [500, 66, 28], alerta: [440, 66, 28], aberta: [720, 256, 34] };
const ALTA = { esc: 437, jarvis: 316, cop: 316 }; // páginas que precisam de mais altura
const tam = m => m === "aberta" && ALTA[pagina] ? [TAM.aberta[0], ALTA[pagina], TAM.aberta[2]] : TAM[m];
const JW = 860, JH = 520, CX = JW / 2;
const suave = matchMedia("(prefers-reduced-motion: reduce)");
let modo = "", pagina = "jarvis", aberta = false, preso = false, cheia = false, alerta = null, alertaT, players = [], dados = { timers: [], tarefas: [], prat: [] }, letras = null, letraOn = false, chave = "", posB = 0, posT = 0, espec = [0, 0, 0, 0, 0], linhaAt = -1, teclando = false, avisos = [], tEntra, tSai, dentro = false;

const toca = () => players.find(p => p.default && p.playing) || players.find(p => p.playing) || players.find(p => p.default) || players[0];
function alvo() {
  if (aberta) return "aberta";
  if (alerta) return "alerta";
  if (["speaking", "listening", "thinking"].includes(st.estado)) return "falando";
  if (dados.timers.length || letraOn && letras?.length && toca()?.playing) return "midia"; // contagem e letra ficam à vista
  return "fechada";
}
// ---- molas: cada medida tem posição e velocidade, então uma animação interrompe a outra sem tranco
const mola = (v, k, c) => ({ x: v, v: 0, a: v, k, c });
const M = { w: mola(112, 300, 25), h: mola(5, 340, 27), r: mola(3, 300, 30), y: mola(-60, 260, 24), s: mola(1, 420, 24), o: mola(0, 120, 13), g: mola(0, 210, 9), x: mola(0, 170, 11) };
let fase = 0;
const corpo = $("corpo"), forma = $("forma"), sombra = $("sombra");
let rodando = false, ultT = 0, laco = false;
// Topo reto, ombros côncavos e base líquida: a onda (o) reage à voz, a barriga (g) à velocidade e o balanço (x) aos gestos
function caminho(w, h, r, o) {
  const l = CX - w / 2, d = CX + w / 2; r = Math.max(2, Math.min(r, h - 1, w / 2)); o = Math.min(o, h * .5);
  const a = l + r, b = d - r, n = 6, A = M.o.x, G = M.g.x, px = M.x.x; let p = `M${l - o} 0Q${l} 0 ${l} ${o}V${h - r}Q${l} ${h} ${a} ${h}`;
  if (Math.abs(A) + Math.abs(G) < .06) return p + `H${b}Q${d} ${h} ${d} ${h - r}V${o}Q${d} 0 ${d + o} 0Z`;
  let ax = a, ay = h, as = 0;
  for (let i = 1; i <= n; i++) {
    const u = i / n, x = a + (b - a) * u, j = Math.sin(Math.PI * u), y = i === n ? h : h + G * j + A * j * (Math.sin(u * 9 + fase * 3.1) * .62 + Math.sin(u * 5.2 - fase * 2.2) * .38), c = (x - ax) * .42;
    p += `C${(ax + c).toFixed(1)} ${ay.toFixed(2)} ${(x - c + px * .08).toFixed(1)} ${y.toFixed(2)} ${x.toFixed(1)} ${y.toFixed(2)}`; ax = x; ay = y;
  }
  return p + `Q${d} ${h} ${d} ${h - r}V${o}Q${d} 0 ${d + o} 0Z`;
}
function desenha(t) {
  const w = M.w.x * M.s.x, h = Math.max(2, M.h.x * M.s.x + M.y.x), p = caminho(w, h, M.r.x, 14);
  forma.setAttribute("d", p); corpo.style.clipPath = `path("${p}")`;
  sombra.style.transform = `translateX(-50%) scale(${(w + 60) / 660},${(h + 34) / 300})`; sombra.style.opacity = Math.min(1, h / 36).toFixed(2);
  const some = M.y.x < -34 ? "hidden" : ""; if (raiz.style.visibility !== some) raiz.style.visibility = some;
}
function passo(t) {
  if (t - ultT < (rodando ? 14 : 30)) { requestAnimationFrame(passo); return; } // mola a 60 qps, onda da voz a 30: a janela transparente é redesenhada na CPU
  const ativo = ["speaking", "listening", "thinking"].includes(st.estado);
  M.o.a = st.estado === "speaking" ? 2 + st.nivel * 13 : st.estado === "listening" ? 1.5 + st.nivel * 9 : st.estado === "thinking" ? 2.4 : 0;
  const dt = Math.min(.034, (t - ultT) / 1000 || .007); ultT = t; let vivo = false; fase += dt * (1 + (ativo ? 1.2 : .2) + st.nivel * 2);
  M.g.v += -M.h.v * dt * 5.2; // a base fica para trás quando a altura muda: efeito gelatina
  for (const k in M) { const m = M[k]; for (let i = 0; i < 4; i++) { const h = dt / 4; m.v += ((m.a - m.x) * m.k - m.v * m.c) * h; m.x += m.v * h; } if (Math.abs(m.a - m.x) > .02 || Math.abs(m.v) > .03) vivo = true; else { m.x = m.a; m.v = 0; } }
  M.g.x = Math.max(-16, Math.min(22, M.g.x)); desenha(t); rodando = ["w", "h", "r", "y", "s"].some(k => M[k].x !== M[k].a);
  if (vivo || ativo && !cheia) requestAnimationFrame(passo); else laco = false; // assentou: para de verdade, custo zero
}
function anda() { rodando = true; if (!laco) { laco = true; ultT = performance.now(); requestAnimationFrame(passo); } }
// ---- faíscas e confete
const fc = $("faiscas"), fg = fc.getContext("2d"); let fs = [], fRod = false;
function fPasso(t) { fg.clearRect(0, 0, JW, JH); fs = fs.filter(p => (p.v -= .0165) > 0); for (const p of fs) { p.vy += p.g; p.vx *= .982; p.x += p.vx; p.y += p.vy; p.a += p.va; fg.globalAlpha = Math.min(1, p.v * 2); fg.fillStyle = p.c; if (p.q) { fg.save(); fg.translate(p.x, p.y); fg.rotate(p.a); fg.fillRect(-p.r, -p.r * .45 * Math.abs(Math.cos(p.a * 1.6)), p.r * 2, p.r * .9 * Math.abs(Math.cos(p.a * 1.6))); fg.restore(); } else { fg.beginPath(); fg.arc(p.x, p.y, p.r * p.v, 0, 7); fg.fill(); } } if (fs.length) requestAnimationFrame(fPasso); else { fRod = false; fg.clearRect(0, 0, JW, JH); } }
function faiscas(x, y, n = 16, festa = false) { if (!festa) return; const cs = [st.cor, "#2a2119", "#2f6fed", "#ff5c86", "#22b573"]; // só confete, e só quando algo termina
  for (let i = 0; i < n && fs.length < 160; i++) { const a = festa ? -Math.PI / 2 + (Math.random() - .5) * 2.4 : Math.random() * 6.28, f = (festa ? 3 : .9) + Math.random() * (festa ? 4 : 2); fs.push({ x, y, vx: Math.cos(a) * f, vy: Math.sin(a) * f, g: festa ? .13 : .015, r: festa ? 3.4 : 1 + Math.random() * 1.7, v: 1, a: Math.random() * 6, va: (Math.random() - .5) * .3, c: cs[i % cs.length], q: festa }); } if (!fRod) { fRod = true; requestAnimationFrame(fPasso); } }
// ---- texto que nasce palavra por palavra e desliza para acompanhar a fala
function frase(id, txt) {
  const e = $(id); if (e.dataset.fr === txt) return; let d = e.firstChild; const velho = e.dataset.fr || "", segue = d && velho && txt.startsWith(velho); e.dataset.fr = txt;
  if (!segue) { d = el("span", "corre"); e.replaceChildren(d); }
  const palavras = (segue ? txt.slice(velho.length) : txt).split(/(?<=\s)/); palavras.forEach((w, i) => { if (!w) return; const s = el("span", "pal", w); d.append(s); s.animate([{ opacity: 0, transform: "translateY(8px)" }, { opacity: 1, transform: "none" }], { duration: 420, delay: Math.min(i, 14) * 34, easing: ENTRA, fill: "backwards" }); });
  const sobra = Math.max(0, d.scrollWidth - e.clientWidth); d.style.transform = `translateX(${-sobra}px)`;
}
const CENA = { fechada: ".c-risco", midia: ".c-fechada", falando: ".c-falando", alerta: ".c-alerta", aberta: ".c-aberta" };
const SAI = "cubic-bezier(.4,0,1,1)", ENTRA = "cubic-bezier(.16,1,.3,1)";
let tCasc;
function cascata(pai, atraso = 60) {
  [...pai.querySelectorAll("[data-e]")].filter(e => e.offsetParent).forEach((e, i) => { e._c?.cancel(); e._c = e.animate([{ opacity: 0, transform: "translateY(16px) scale(.94)" }, { opacity: 1, transform: "none" }], { duration: 520, delay: atraso + i * 38, easing: ENTRA, fill: "backwards" }); });
  clearTimeout(tCasc); tCasc = setTimeout(solta, atraso + 1000);
}
function solta() { // trava: se uma entrada emperrar, o item aparece assim mesmo
  document.querySelectorAll("[data-e]").forEach(e => { if (e._c && e._c.playState !== "idle") e._c.cancel(); e._c = null; });
  document.querySelectorAll("section:not(.foi)").forEach(x => x.getAnimations().forEach(y => y.effect?.getComputedTiming().duration === 460 && y.cancel()));
}
function troca(de, para) {
  const A = CENA[de] && document.querySelector(CENA[de]), B = document.querySelector(CENA[para]);
  if (A !== B) {
    if (A) { A.getAnimations().forEach(x => x.cancel()); A.animate([{ opacity: 1, transform: "none", visibility: "visible" }, { opacity: 0, transform: "scale(.93) translateY(-5px)", visibility: "visible" }], { duration: 130, easing: SAI }); A.classList.remove("on"); }
    B.getAnimations().forEach(x => x.cancel()); B.classList.add("on");
    B.animate([{ opacity: 0, transform: "scale(.9) translateY(-9px)" }, { opacity: 1, transform: "none" }], { duration: 440, delay: 70, easing: ENTRA, fill: "backwards" });
    cascata(B, 110);
  }
  // a esfera viaja e cresce junto
  const E = { fechada: [34, -20, .2], midia: [0, 5, .5], falando: [2, 6, 1.04], alerta: [2, 6, 1.04], aberta: [22, 74, 2.2] }[para], x = CX - TAM[para][0] / 2 + 12 + E[0];
  $("esf").style.transform = `translate(${x}px,${E[1]}px) scale(${E[2]})`; $("esf").style.opacity = para === "aberta" || para === "fechada" ? 0 : 1;
}
const med = document.createElement("canvas").getContext("2d"); med.font = '13px "Segoe UI Variable Text","Segoe UI"';
function ajustar() {
  const m = alvo(), vivo = letraOn && letras?.length && linhaAt >= 0 && toca()?.playing && !dados.timers.length;
  TAM.midia[0] = vivo ? Math.max(200, Math.min(420, Math.round(med.measureText(letras[linhaAt][1] || "♪").width * 1.06 + 128))) : 236;
  const [w, h, r] = tam(m);
  mostraEscritorio(m === "aberta" && pagina === "esc" && !cheia);
  if (m === modo) { // mesma cena com outra medida (letra maior, página mais alta): só a mola anda
    if (M.w.a === w && M.h.a === h) return;
    M.w.k = 260; M.w.c = 26; M.h.k = 250; M.h.c = 27; M.w.a = w; M.h.a = h; raiz.style.setProperty("--w", w + "px"); raiz.style.setProperty("--h", h + "px");
    if (m === "midia") $("esf").style.transform = `translate(${CX - w / 2 + 12}px,5px) scale(.5)`; anda(); acao("area", [w, h]); return;
  }
  const de = modo; modo = m; raiz.dataset.modo = m; if (m === "alerta") { setTimeout(() => faiscas(CX - 180, 34, 22), 160); M.g.v += 120; st.giro = 8; } if (m === "falando") st.giro = 6; if (m === "aberta") { M.g.v += 90; M.o.x = 4; }
  raiz.style.setProperty("--w", w + "px"); raiz.style.setProperty("--h", h + "px");
  const cresce = w * h > M.w.x * M.h.x; M.w.k = cresce ? 300 : 360; M.w.c = cresce ? 22 : 31; M.h.k = cresce ? 330 : 380; M.h.c = cresce ? 24 : 32;
  M.w.a = w; M.h.a = h; M.r.a = r; anda(); troca(de, m); acao("area", [w, h]); if (m === "aberta") pilula(false); pedeSom();
}
const teclado = v => acao("teclado", v);
const hhmm = s => Math.floor(s / 60) + ":" + String(Math.floor(s % 60)).padStart(2, "0");
const por = (i, v) => { const e = $(i); if (e.textContent !== v) e.textContent = v; };
const muda = {}; const se = (k, v, f) => { const j = JSON.stringify(v); if (muda[k] !== j) { muda[k] = j; f(); } };
const el = (t, c, x) => { const e = document.createElement(t); if (c) e.className = c; if (x !== undefined) e.textContent = x; return e; };

function pinta() {
  raiz.style.setProperty("--cor", st.estado === "listening" ? "#1755c8" : st.estado === "error" ? "#b92a23" : ["off", "dormindo"].includes(st.estado) ? "#75695a" : `rgb(${tinta(st.cor).join()})`);
  const ne = trabalhando(); $("nesc").hidden = !ne; por("nesc", String(ne)); raiz.dataset.equipe = ne ? "sim" : ""; if (["speaking", "listening", "thinking"].includes(st.estado) && !cheia) anda();
  raiz.dataset.estado = st.estado; raiz.dataset.pagina = pagina;
  const p = toca(), t = dados.timers[0];
  // fechada
  por("cdir", t ? hhmm(t.left) : p?.playing ? "" : new Date().toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" }));
  por("ctxt", t ? t.label : p?.playing ? (letraOn && letras?.length && linhaAt >= 0 ? letras[linhaAt][1] || "♪" : p.title) : "");
  $("barras").hidden = !!t || !p?.playing;
  // conversa
  por("fest", ROTULO[st.estado] || "");
  const u = st.falas.at(-1); frase("ftxt", st.estado === "listening" ? "Pode falar" : u && u[0] === "jarvis" ? u[1].slice(0, 900) : u && u[0] === "you" ? u[1].slice(0, 150) : "");
  // alerta
  if (alerta) { por("atit", alerta[0]); frase("atxt", alerta[1] || ""); }
  // páginas
  document.querySelectorAll("#abas [data-p]").forEach(b => { const on = b.dataset.p === pagina; b.setAttribute("aria-selected", on); b.tabIndex = on ? 0 : -1; $("p-" + b.dataset.p).hidden = !on; });
  por("jest", ROTULO[st.estado] + (st.modo && st.modo !== "normal" ? ", modo " + st.modo : ""));
  por("jdorme", st.estado === "dormindo" ? "Acordar" : "Dormir");
  se("falas", st.falas, () => { $("jfalas").replaceChildren(...st.falas.filter(f => f[0] !== "sys").slice(-2).map(([q, x]) => el("p", q, x))); $("jfalas").scrollTop = 1e6; });
  if (p && muda.faixa !== p.title) { if (muda.faixa && !aberta) { M.s.v += 1.1; faiscas(CX - M.w.x / 2 + 26, 18, 12); anda(); $("ctxt").animate([{ opacity: 0, transform: "translateY(12px)" }, { opacity: 1, transform: "none" }], { duration: 480, easing: ENTRA }); } muda.faixa = p.title; } por("mtit", p ? p.title || "Sem título" : "Nada tocando"); por("maut", p ? p.author : "Abra uma música ou vídeo");
  $("mbtn").hidden = !p; por("mplay", p?.playing ? "❚❚" : "▶"); $("mplay").setAttribute("aria-label", p?.playing ? "Pausar" : "Tocar");
  const capa = p?.thumbnail ? convertFileSrc(p.thumbnail) : ""; if ($("mcapa").dataset.s !== capa) { $("mcapa").dataset.s = capa; $("mcapa").src = capa || "data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7"; }
  $("mbar").style.transform = `scaleX(${p && p.timeline.end > 0 ? Math.max(0, Math.min(1, p.timeline.position / p.timeline.end)) : 0})`; $("mprog").hidden = !(p && p.timeline.end > 0);
  se("lista", dados.tarefas, () => {
    const tf = dados.tarefas.map(x => { const l = el("label", x.done ? "feita" : ""), c = el("input"); l.dataset.e = ""; c.type = "checkbox"; c.checked = x.done; c.onchange = () => { l.classList.toggle("feita", c.checked); if (c.checked) { const r = c.getBoundingClientRect(); faiscas(r.left + 9, r.top + 9, 26, true); M.g.v += 90; st.giro = 8; anda(); } acao("task_toggle", x.id); }; const z = el("button", "x", "✕"); z.setAttribute("aria-label", "Remover " + x.text); z.onclick = e => { e.preventDefault(); l.animate([{ opacity: 1, transform: "none" }, { opacity: 0, transform: "translateX(40px)" }], { duration: 220, easing: SAI, fill: "forwards" }).onfinish = () => acao("task_remove", x.id); }; l.append(c, el("span", "", x.text), z); return l; });
    $("lista").replaceChildren(...tf);
    if (!$("lista").children.length) $("lista").append(el("p", "m", "Nada pendente por aqui."));
  });
  se("avisos", avisos, () => { $("avisos").replaceChildren(...avisos.slice(0, 8).map(a => { const r = el("div", "av"); r.dataset.e = ""; r.append(el("strong", "", a.app), el("span", "", a.txt)); return r; })); if (!avisos.length) $("avisos").append(el("p", "m", "Sem notificações.")); });
  // foco
  const ft = dados.timers[0]; por("fnome", ft ? ft.label : "Escolha um tempo de foco"); por("fhora", ft ? hhmm(ft.left) : "25:00"); $("arco").style.strokeDashoffset = 326.7 * (ft ? 1 - ft.left / ft.total : 0); $("fmais").disabled = $("fpara").disabled = !ft;
  // prateleira
  se("prat", dados.prat, () => { $("prat").replaceChildren(...(dados.prat || []).map(x => { const c = el("div", "arq"), t = el("span", "tipo", x.tipo), n = el("span", "nm", x.nome), bs = el("div", "ab"); n.title = x.nome; c.dataset.e = "";
    for (const [r, a, d] of [["Copiar", "prat_copia", "Copiar " + x.nome], ["Abrir", "prat_abre", "Abrir " + x.nome], ["Jarvis", "prat_jarvis", "Jarvis resume " + x.nome], ["✕", "prat_tira", "Tirar " + x.nome]]) { const b = el("button", "", r); b.setAttribute("aria-label", d); b.onclick = () => { if (a === "prat_tira") c.animate([{ opacity: 1, transform: "none" }, { opacity: 0, transform: "scale(.6)" }], { duration: 200, easing: SAI, fill: "forwards" }).onfinish = () => acao(a, x.id); else acao(a, x.id); }; bs.append(b); }
    c.append(t, n, bs); return c; })); if (!dados.prat?.length) $("prat").append(el("p", "m", "Solte arquivos aqui ou copie no Explorador e toque em Colar arquivo.")); });
  // copiados
  se("cop", dados.cop, () => { $("cops").replaceChildren(...(dados.cop || []).map(x => { const l = el("div", "cp"), t = el("button", "cpt", x.txt), e = el("button", "", "Explicar"); t.title = "Copiar de novo"; t.onclick = () => acao("cop_usa", x.id); e.onclick = () => { acao("cop_explica", x.id); irPag("jarvis"); }; l.append(t, e); return l; })); if (!dados.cop?.length) $("cops").append(el("p", "m", "O que tu copiar aparece aqui. Toque para copiar de novo.")); });
  // letra
  const k = p ? p.title + "|" + p.author : ""; if (k !== chave) { chave = k; letras = null; linhaAt = -1; if (letraOn) pedeLetra(); }
  $("letras").hidden = !letraOn; $("p-musica").classList.toggle("comletra", letraOn); $("mletra").setAttribute("aria-pressed", letraOn);
  ajustar();
}
function pedeLetra() { const p = toca(); if (p) acao("letra", [p.title, p.author, p.timeline.end / 1e9 || 0]); se("letras", "carrega" + chave, () => $("letras").replaceChildren(el("p", "m", "Procurando a letra…"))); }
function desenhaLetra() { $("letras").replaceChildren(...(letras.length ? letras.map(x => el("p", "", x[1] || "♪")) : [el("p", "m", "Não achei a letra desta faixa.")])); muda.letras = null; linhaAt = -1; }
function sincroniza() { // a linha atual cresce e a lista desliza até ela
  if (!letraOn || !letras?.length) return; const t = posB + (toca()?.playing ? (performance.now() - posT) / 1000 : 0); let i = letras.length - 1; while (i >= 0 && letras[i][0] > t + .15) i--;
  if (i === linhaAt) return; linhaAt = i; const ps = $("letras").children; for (let j = 0; j < ps.length; j++) ps[j].className = j === i ? "on" : "";
  const y = i >= 0 && ps[i] ? ps[i].offsetTop - 60 : 0; $("letras").style.setProperty("--y", -Math.max(0, y) + "px"); pinta();
}
// conta para o Jarvis o que está tocando (a ilha do celular mostra)
let ultMid = "";
function contaMidia(f) {
  const p = toca(), v = p ? { titulo: p.title || "", autor: p.author || "", tocando: !!p.playing, pos: p.timeline.position / 1e9, dur: p.timeline.end / 1e9 } : null;
  const k = v ? [v.titulo, v.autor, v.tocando, v.dur, Math.round(v.pos - (v.tocando ? performance.now() / 1000 : 0)) >> 2].join("|") : ""; if (k !== ultMid || f) { ultMid = k; acao("midia", v); }
}
function relogio(l) { players = l || []; const p = toca(); posB = p ? p.timeline.position / 1e9 : 0; posT = performance.now(); }
// visualizador: 5 faixas (grave a agudo) medidas do som que sai do PC; sem som, fica parado
const barr = [...document.querySelectorAll("#barras i")], bv = [0, 0, 0, 0, 0]; let dancando = false, tSom = 0, pedindo = false, danQ = 0;
function som(f) { if (!Array.isArray(f) || f.length !== 5) return; espec = f; tSom = performance.now(); if (st.estado === "idle") st.nivel = f[0] * .55; if (!dancando) { dancando = true; requestAnimationFrame(danca); } }
function danca(t) {
  const velho = t - tSom > 140; if (velho) { espec = [0, 0, 0, 0, 0]; if (st.estado === "idle") st.nivel = 0; }
  const dt = Math.min(50, t - danQ); danQ = t; let mexe = false;
  for (let i = 0; i < 5; i++) { const a = espec[i], k = 1 - Math.exp(-dt / (a > bv[i] ? 22 : 95)); bv[i] += (a - bv[i]) * k; if (bv[i] > .004) mexe = true; barr[i].style.transform = `scaleY(${(.12 + bv[i] * .88).toFixed(3)})`; }
  if (mexe || !velho) requestAnimationFrame(danca); else dancando = false;
}
function pedeSom() { const q = !!toca()?.playing && !cheia && !st.leve && modo === "midia"; if (q !== pedindo) { pedindo = q; acao("som", q); } }
function avisar(tit, txt, ms = 4500, botao = null) { $("abtn").hidden = !botao; if (botao) { $("abtn").textContent = botao[0]; $("abtn").onclick = () => { botao[1](); alerta = null; pinta(); }; } if (modo === "alerta") { M.s.v = 1.3; anda(); } alerta = [tit, txt]; clearTimeout(alertaT); alertaT = setTimeout(() => { alerta = null; pinta(); }, ms); pinta(); }
function abrir(v) { if (v === aberta) return; aberta = v; if (v) { alerta = null; const p = toca(); if (p?.playing && !["speaking", "listening", "thinking"].includes(st.estado)) pagina = "musica"; acao("dados"); } else preso = false; pinta(); }
const PAGS = ["jarvis", "esc", "musica", "foco", "dia", "prat", "cop", "avisos"];
let dizT; function diz(t) { $("diz").textContent = t; $("diz").animate([{ opacity: 0, transform: "translate(-50%,14px) scale(.9)" }, { opacity: 1, transform: "translate(-50%,0)" }], { duration: 380, easing: ENTRA }); $("diz").classList.add("on"); clearTimeout(dizT); dizT = setTimeout(() => $("diz").classList.remove("on"), 2600); }
function pilula(anima) { const b = document.querySelector(`#abas [data-p=${pagina}]`), f = $("pil"); f.style.transitionDuration = anima ? "" : "0s"; f.style.width = b.offsetWidth + "px"; f.style.transform = `translateX(${b.offsetLeft}px)`; }
function irPag(n) { // a página desliza para o lado certo e a pílula corre até a aba
  if (n === pagina) return; const d = PAGS.indexOf(n) > PAGS.indexOf(pagina) ? 1 : -1, a = $("p-" + pagina), b = $("p-" + n);
  document.querySelectorAll("section.foi").forEach(x => { x.classList.remove("foi"); x.inert = false; x.getAnimations().forEach(y => y.cancel()); });
  b.getAnimations().forEach(y => y.cancel()); a.getAnimations().forEach(y => y.cancel());
  a.classList.add("foi"); a.inert = true; const fim = () => { a.classList.remove("foi"); a.inert = false; };
  const sai = a.animate([{ opacity: 1, transform: "none" }, { opacity: 0, transform: `translateX(${-60 * d}px) scale(.96)` }], { duration: 170, easing: SAI }); sai.onfinish = fim;
  pagina = n; pinta(); pilula(true);
  b.animate([{ opacity: 0, transform: `translateX(${80 * d}px) scale(.97)` }, { opacity: 1, transform: "none" }], { duration: 460, delay: 40, easing: ENTRA, fill: "backwards" }); cascata(b, 60);
}
const textos = o => { const r = []; const v = x => { if (!x) return; if (Array.isArray(x)) x.forEach(v); else if (typeof x === "object") { if (typeof x.$value === "string" && x.$value.trim()) r.push(x.$value.trim()); Object.entries(x).forEach(([k, y]) => typeof y === "object" && !/action|audio|image/i.test(k) && v(y)); } }; v(o?.visual || o); return r; };
let vistos = null;
function recebeAvisos(l) {
  avisos = (l || []).slice().sort((a, b) => b.date - a.date).map(n => ({ id: n.id, app: n.appName, txt: textos(n.content).join(" · ").slice(0, 160) }));
  const novos = vistos ? avisos.filter(a => !vistos.has(a.id)) : []; vistos = new Set(avisos.map(a => a.id));
  if (novos.length) avisar(novos[0].app, novos[0].txt || "Nova notificação"); else pinta();
}
const cmd = (c, a) => invoke(c, a).catch(() => null);

(async () => {
  await widget.init({ saveAndRestoreLastRect: false });
  const d = devicePixelRatio || 1, W = Math.round(screen.width * d), l = Math.round((W - JW * d) / 2);
  await widget.setPosition({ left: l, top: 0, right: l + Math.round(JW * d), bottom: Math.round(JH * d) }).catch(() => {});
  esfera($("esf"), 130, () => !cheia && modo !== "aberta" && modo !== "fechada"); esfera($("esf2"), 340, () => modo === "aberta" && pagina === "jarvis");
  ligar(m => {
    if (m.type === "dados") { const antes = dados.timers.length, resta = antes ? dados.timers[0].left : 99; dados = m; if (antes && !m.timers.length && !parei && resta < 7) { const n = ultTimer; for (const x of [CX - 180, CX, CX + 180]) faiscas(x, 46, 26, true); avisar(n === "Pomodoro" || n === "Foco longo" ? "Foco concluído" : "Tempo encerrado", n === "Pomodoro" ? "Que tal uma pausa?" : "", 12000, ["Mais 5 min", () => acao("timer_add", [300, n || "Timer"])]); } if (m.timers.length) ultTimer = m.timers[0].label; parei = false; }
    if (m.type === "agentes" || m.type === "state") recebeEscritorio(m);
    if (m.type === "hello") acao("agentes");
    if (m.type === "som") { som(m.f); return; }
    if (m.type === "diz") diz(m.txt);
    if (m.type === "mctl") { const p = toca(); if (p) { if (m.c === "seek") { if (p.timeline.end) cmd(SeelenCommand.MediaSeek, { id: p.umid, position: Math.round(m.v * p.timeline.end) }); } else cmd({ toggle: SeelenCommand.MediaTogglePlayPause, next: SeelenCommand.MediaNext, prev: SeelenCommand.MediaPrev }[m.c], { id: p.umid }); } return; }
    if (m.type === "olho") { st.olho = m.v; return; }
    if (m.type === "letra" && toca() && m.chave === toca().title) { letras = m.linhas; desenhaLetra(); sincroniza(); }
    if (m.type === "cheia") { cheia = m.v; if (cheia) { aberta = false; alerta = null; } M.y.a = cheia ? -70 : 0; anda(); }
    if (m.type === "mouse") rato(m.v);
    if (m.type === "leve") pedeSom();
    if (m.type === "hello") pedindo = false, pedeSom(), contaMidia(true);
    if (m.type === "hello") acao("area", tam(modo || "fechada").slice(0, 2));
    if (m.type === "modo") avisar("Jarvis", "Modo " + m.nome);
    if (m.type === "add" && m.who === "jarvis" && st.estado === "idle") avisar("Jarvis", m.text || "");
    pinta();
  }, "ilha");
  const midia = l => { relogio(l); pedeSom(); contaMidia(); pinta(); };
  cmd(SeelenCommand.GetMediaSessions).then(midia); subscribe(SeelenEvent.MediaSessions, e => midia(e.payload));
  setInterval(sincroniza, 120);
  let saida = null; const vols = l => { const o = Array.isArray(l) ? (Array.isArray(l[0]) ? l[0] : l) : []; saida = o.find(x => x.isDefaultMultimedia) || saida; if (saida && document.activeElement !== $("vol")) $("vol").value = Math.round(saida.volume * 100); };
  cmd(SeelenCommand.GetMediaDevices).then(vols); subscribe(SeelenEvent.MediaOutputs, e => vols(e.payload));
  $("vol").oninput = () => saida && cmd(SeelenCommand.SetVolumeLevel, { deviceId: saida.id, sessionId: null, level: $("vol").value / 100 });
  $("vol").onchange = () => $("vol").blur();
  $("mletra").onclick = () => { letraOn = !letraOn; if (letraOn) pedeLetra(); pinta(); cascata($("p-musica"), 0); };
  let parei = false, ultTimer = ""; document.querySelectorAll("[data-t]").forEach(b => b.onclick = () => { parei = true; acao("timer_cancel"); acao("timer_add", [+b.dataset.t, b.dataset.n]); ultTimer = b.dataset.n; });
  $("fpara").onclick = () => { parei = true; acao("timer_cancel"); };
  $("fmais").onclick = () => { const t = dados.timers[0]; if (t) { parei = true; acao("timer_cancel", t.id); acao("timer_add", [Math.min(14400, t.left + 300), t.label]); } };
  $("pcola").onclick = () => acao("prat_cola"); $("plimpa").onclick = () => acao("prat_limpa");
  for (const c of document.querySelectorAll(".campo")) { // digitar na ilha: a janela só aceita teclado enquanto o campo está em uso
    c.addEventListener("pointerdown", () => teclado(true)); c.onfocus = () => { teclando = true; };
    c.onblur = () => { teclando = false; teclado(false); if (!dentro && !preso) abrir(false); }; c.onkeydown = e => { if (e.key === "Escape") c.blur(); };
  }
  $("fperg").onsubmit = e => { e.preventDefault(); const v = $("perg").value.trim(); if (v) { acao("perguntar", v); $("perg").value = ""; } };
  window.ilhaHost?.atalho?.(() => { if (cheia) return; if (document.activeElement === $("perg") && aberta) { $("perg").blur(); return; } teclando = true; teclado(true); abrir(true); irPag("jarvis"); setTimeout(() => $("perg").focus(), 120); });
  $("jtela").onclick = () => acao("ver_tela"); $("jcop").onclick = () => acao("cop_explica"); $("jdia").onclick = () => acao("briefing"); $("climpa").onclick = () => acao("cop_limpa");
  $("fnova").onsubmit = e => { e.preventDefault(); const v = $("nova").value.trim(); if (v) { acao("task_add", v); $("nova").value = ""; } };
  try { // soltar arquivos na ilha
    const ev = e => { const t = e.payload.type; $("zona").classList.toggle("solta", t === "enter" || t === "over"); if (t === "enter") { clearTimeout(tSai); clearTimeout(tEntra); abrir(true); irPag("prat"); } if (t === "drop") { acao("prat_add", e.payload.paths); M.s.v = 1.6; M.g.v += 200; anda(); faiscas(CX, 120, 30); diz("Guardado na prateleira"); } };
    Promise.resolve(widget.webview?.onDragDropEvent?.(ev)).catch(() => {});
  } catch { }
  cmd(SeelenCommand.GetNotifications).then(recebeAvisos);
  subscribe(SeelenEvent.Notifications, e => recebeAvisos(e.payload));
  function rato(v) { // passa o mouse: respira de leve e só depois abre
    if (v === dentro) return; dentro = v;
    if (v) { clearTimeout(tSai); clearTimeout(tEntra); if (!aberta) tEntra = setTimeout(() => { st.giro = 5; abrir(true); }, 160); } // 160 ms: passar reto pela borda não abre
    else { clearTimeout(tEntra); tSai = setTimeout(() => { if (!preso && !teclando) abrir(false); }, 450); }
  }
  addEventListener("pointermove", e => { const [w, h] = tam(modo); rato(Math.abs(e.clientX - CX) < w / 2 + 4 && e.clientY < h + 4); });
  document.addEventListener("pointerleave", () => rato(false));
  $("fixa").onclick = () => { preso = !preso; $("fixa").setAttribute("aria-pressed", preso); };
  document.querySelectorAll("#abas [data-p]").forEach(b => b.onclick = () => irPag(b.dataset.p));
  $("abas").addEventListener("keydown", e => { const l = [...$("abas").querySelectorAll("[data-p]")], i = l.findIndex(b => b.dataset.p === pagina), d = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0; if (d) { const b = l[(i + d + l.length) % l.length]; b.click(); b.focus(); } });
  let roda = 0; raiz.addEventListener("wheel", e => { if (!aberta || e.target.closest(".rola") || Date.now() - roda < 320) return; roda = Date.now(); const i = PAGS.indexOf(pagina); irPag(PAGS[(i + (e.deltaY > 0 ? 1 : PAGS.length - 1)) % PAGS.length]); }, { passive: true });
  $("jfala").onclick = () => acao(st.estado === "dormindo" ? "wake" : "talk"); $("jpara").onclick = () => acao("stop");
  $("jdorme").onclick = () => acao(st.estado === "dormindo" ? "wake" : "sleep");
  const id = () => ({ id: toca()?.umid });
  // barra de progresso: clicar ou arrastar pula para o ponto; as setas andam 5 s
  let puxa = null; const prog = $("mprog"), mostra = v => { const p = toca(); if (!p) return; p.timeline.position = v; prog.classList.add("ja"); $("mbar").style.transform = `scaleX(${Math.max(0, Math.min(1, v / p.timeline.end))})`; };
  const pula = v => { const p = toca(); if (!p?.timeline.end) return; v = Math.round(Math.max(0, Math.min(p.timeline.end, v))); mostra(v); posB = v / 1e9; posT = performance.now(); cmd(SeelenCommand.MediaSeek, { id: p.umid, position: v }); setTimeout(() => prog.classList.remove("ja"), 300); };
  const ponto = e => { const r = prog.getBoundingClientRect(); return Math.max(0, Math.min(1, (e.clientX - r.left) / r.width)) * (toca()?.timeline.end || 0); };
  prog.onpointerdown = e => { if (e.button) return; prog.setPointerCapture(e.pointerId); puxa = ponto(e); mostra(puxa); };
  prog.onpointermove = e => { if (puxa !== null) mostra(puxa = ponto(e)); };
  prog.onpointerup = () => { if (puxa !== null) { const v = puxa; puxa = null; pula(v); } }; prog.onpointercancel = () => { puxa = null; prog.classList.remove("ja"); };
  prog.onkeydown = e => { const d = { ArrowLeft: -5e9, ArrowRight: 5e9 }[e.key]; if (d) { e.preventDefault(); pula((toca()?.timeline.position || 0) + d); } };
  $("mplay").onclick = () => cmd(SeelenCommand.MediaTogglePlayPause, id()); $("mprox").onclick = () => cmd(SeelenCommand.MediaNext, id()); $("mant").onclick = () => cmd(SeelenCommand.MediaPrev, id());
  $("alimpa").onclick = () => cmd(SeelenCommand.NotificationsCloseAll);
  setInterval(() => { if (cheia) return; dados.timers.forEach(t => t.left = Math.max(0, t.left - 1)); const p = toca(); if (p?.playing && p.timeline.end) p.timeline.position = Math.min(p.timeline.end, p.timeline.position + 1e9); pedeSom(); pinta(); }, 1000);
  let vez = 0; setInterval(() => { if (aberta || ++vez % 2) acao("dados"); }, 2500); // fechada pergunta menos: só para mostrar contagem iniciada por voz
  $("mcapa").onerror = () => { if ($("mcapa").src !== "data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7") $("mcapa").src = "data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7"; };
  pinta(); await widget.ready(); M.y.a = 0; M.w.x = 40; anda(); if (document.fonts) document.fonts.ready.then(() => pilula(false));
})();
