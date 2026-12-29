// Ilha do escritório: a mesma ilha do Jarvis (molas, forma líquida, luz interna, fio, faíscas, esfera),
// só que deitada na borda direita. Fechada mostra ESCRITÓRIO em pé; com o mouse em cima abre o escritório.
const esf = { cor: "#d8b25a" }; // sem a esfera do Jarvis: só guarda a cor

const $ = i => document.getElementById(i), raiz = $("ilha");
const JW = 620, JH = 420, CY = JH / 2;            // a borda da tela é x = JW; "comprimento" corre em y, "fundura" em x
const TAM = { fechada: [214, 40, 20], aberta: [372, 590, 30] }; // [comprimento, fundura, raio]
export const st = { estado: "off" };
let ws, espera = 800, modo = "fechada", estado = "livre";
export function acao(a, arg) { if (ws && ws.readyState === 1) ws.send(JSON.stringify({ action: a, arg })); }
export const aberto = () => modo === "aberta";

// ---- molas (as mesmas da ilha do Jarvis): posição + velocidade, uma animação interrompe a outra sem tranco
const mola = (v, k, c) => ({ x: v, v: 0, a: v, k, c });
const M = { w: mola(60, 300, 25), h: mola(10, 340, 27), r: mola(18, 300, 30), s: mola(.6, 420, 24), o: mola(0, 120, 13), g: mola(0, 210, 9) };
const forma = $("forma"), fio = $("fio"), corpo = $("corpo"), sombra = $("sombra");
let rodando = true, ultT = 0, fase = 0;
const P = (X, Y) => `${(JW - Y).toFixed(1)} ${X.toFixed(1)}`; // gira a ilha: o topo dela vira a borda direita
function caminho(w, h, r, o) { // ombros côncavos colados na borda e base líquida (onda o, barriga g)
  const l = CY - w / 2, d = CY + w / 2; r = Math.max(2, Math.min(r, h - 1, w / 2)); o = Math.min(o, h * .5);
  const a = l + r, b = d - r, n = 6, A = M.o.x, G = M.g.x;
  let p = `M${P(l - o, 0)}Q${P(l, 0)} ${P(l, o)}L${P(l, h - r)}Q${P(l, h)} ${P(a, h)}`;
  if (Math.abs(A) + Math.abs(G) < .06) p += `L${P(b, h)}`;
  else {
    let ax = a, ay = h;
    for (let i = 1; i <= n; i++) {
      const u = i / n, x = a + (b - a) * u, j = Math.sin(Math.PI * u), y = i === n ? h : h + G * j + A * j * (Math.sin(u * 9 + fase * 3.1) * .62 + Math.sin(u * 5.2 - fase * 2.2) * .38), c = (x - ax) * .42;
      p += `C${P(ax + c, ay)} ${P(x - c, y)} ${P(x, y)}`; ax = x; ay = y;
    }
  }
  return p + `Q${P(d, h)} ${P(d, h - r)}L${P(d, o)}Q${P(d, 0)} ${P(d + o, 0)}Z`;
}
function desenha(t) {
  const resp = Math.sin(t / (estado === "livre" ? 1900 : 1150)) * (modo === "fechada" ? .011 : .004);
  const w = M.w.x * M.s.x * (1 + resp), h = Math.max(2, M.h.x * M.s.x * (1 - resp * .6)), p = caminho(w, h, M.r.x, 14);
  forma.setAttribute("d", p); fio.setAttribute("d", p); corpo.style.clipPath = `path("${p}")`;
  sombra.style.transform = `translateY(-50%) scale(${(h + 40) / 200},${(w + 70) / 300})`;
}
function passo(t) {
  requestAnimationFrame(passo);
  if (document.hidden || document.body.classList.contains("leve")) { ultT = t; return; }
  const ativo = estado !== "livre";
  M.o.a = estado === "reuniao" ? 3.2 : estado === "ativo" ? 2.4 : 0;
  if (!rodando && !ativo && t - ultT < (modo === "aberta" ? 33 : 90)) return; // parada: só respira
  const dt = Math.min(.034, (t - ultT) / 1000 || .007); ultT = t; let vivo = false; fase += dt * (1 + (ativo ? 1.2 : .2));
  M.g.v += -M.h.v * dt * 5.2; // a base fica para trás quando a fundura muda: efeito gelatina
  for (const k in M) { const m = M[k]; for (let i = 0; i < 4; i++) { const q = dt / 4; m.v += ((m.a - m.x) * m.k - m.v * m.c) * q; m.x += m.v * q; } if (Math.abs(m.a - m.x) > .02 || Math.abs(m.v) > .03) vivo = true; else { m.x = m.a; m.v = 0; } }
  M.g.x = Math.max(-16, Math.min(22, M.g.x)); desenha(t); aura(t); rodando = vivo;
}
const anda = () => { rodando = true; };

// ---- luz interna: manchas de cor em baixa resolução perto da base
const ac = $("aura"), ag = ac.getContext("2d"); let corA = [216, 178, 90], corB = [90, 120, 255], forca = 0, ultA = 0;
const hexa = h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16)), gira = ([r, g, b]) => [b * .75 + r * .25, r * .55 + b * .3, g * .55 + 110];
function aura(t) {
  if (t - ultA < (estado !== "livre" ? 22 : modo === "aberta" ? 40 : 125)) return; const q = 1 - Math.exp(-(t - ultA) / 420); ultA = t;
  const off = document.body.classList.contains("off"), a = off ? [80, 84, 92] : hexa(esf.cor || "#d8b25a"), b = estado === "ativo" ? [150, 90, 255] : gira(a);
  for (let i = 0; i < 3; i++) { corA[i] += (a[i] - corA[i]) * q; corB[i] += (b[i] - corB[i]) * q; }
  const alvoF = estado !== "livre" ? .85 : modo === "aberta" ? .5 : off ? .05 : .2; forca += (alvoF - forca) * q;
  const W = ac.width, H = ac.height, ex = W / JW, ww = M.w.x * ex, hh = M.h.x * ex, s = t / 1000; ag.clearRect(0, 0, W, H); ag.globalCompositeOperation = "lighter";
  for (let i = 0; i < 5; i++) {
    const c = i % 2 ? corB : corA, y = CY * ex + Math.sin(s * (.5 + i * .13) + i * 1.9) * ww * .46, x = W - hh * (.95 + .22 * Math.sin(s * .7 + i * 2.3)),
      r = (hh * .5 + 16 * ex * 4) * (.8 + .25 * Math.sin(s * .9 + i)), g = ag.createRadialGradient(x, y, 0, x, y, r), C = c.map(Math.round).join();
    g.addColorStop(0, `rgba(${C},${.42 * forca})`); g.addColorStop(1, `rgba(${C},0)`); ag.fillStyle = g; ag.fillRect(x - r, y - r, 2 * r, 2 * r);
  }
  raiz.style.setProperty("--luz", `rgb(${corA.map(v => v >> 2 << 2).join()})`); raiz.style.setProperty("--luz2", `rgb(${corB.map(v => v >> 2 << 2).join()})`);
}

// ---- faíscas (as mesmas da ilha)
const fc = $("faiscas"), fg = fc.getContext("2d"); let fs = [], fRod = false;
function fPasso() { fg.clearRect(0, 0, JW, JH); fs = fs.filter(p => (p.v -= .0165) > 0); for (const p of fs) { p.vy += p.g; p.vx *= .982; p.x += p.vx; p.y += p.vy; fg.globalAlpha = Math.min(1, p.v * 2); fg.fillStyle = p.c; fg.beginPath(); fg.arc(p.x, p.y, p.r * p.v, 0, 7); fg.fill(); } if (fs.length) requestAnimationFrame(fPasso); else { fRod = false; fg.clearRect(0, 0, JW, JH); } }
function faiscas(x, y, n = 16) { const cs = ["#ffffff", getComputedStyle(raiz).getPropertyValue("--luz"), getComputedStyle(raiz).getPropertyValue("--luz2")]; for (let i = 0; i < n && fs.length < 160; i++) { const a = Math.random() * 6.28, f = .9 + Math.random() * 2; fs.push({ x, y, vx: Math.cos(a) * f, vy: Math.sin(a) * f, g: .015, r: 1 + Math.random() * 1.7, v: 1, c: cs[i % cs.length] }); } if (!fRod) { fRod = true; requestAnimationFrame(fPasso); } }

// ---- trocar de cena com mola (cresce com mola mais solta, encolhe mais firme)
function vai(m) {
  if (m === modo) return; modo = m; raiz.dataset.modo = m;
  const [w, h, r] = TAM[m], cresce = w * h > M.w.x * M.h.x;
  M.w.k = cresce ? 300 : 360; M.w.c = cresce ? 22 : 31; M.h.k = cresce ? 330 : 380; M.h.c = cresce ? 24 : 32;
  M.w.a = w; M.h.a = h; M.r.a = r; if (m === "aberta") { M.g.v += 90; M.o.x = 4; esf.giro = 6; setTimeout(() => faiscas(JW - 30, CY - 150, 14), 120); }
  document.querySelectorAll(".cena").forEach(c => c.classList.toggle("on", c.classList.contains("c-" + m)));
  acao("area", [h, w]); anda();
}
// passa o mouse (o servidor avisa): respira de leve e só depois abre; tira: fecha com uma folga
let tEntra, tSai;
function rato(v) {
  if (v) { clearTimeout(tSai); M.g.v += 70; esf.giro = 5; M.s.a = modo === "aberta" ? 1 : 1.05; anda(); tEntra = setTimeout(() => { M.s.a = 1; vai("aberta"); }, 110); }
  else { clearTimeout(tEntra); M.s.a = 1; anda(); tSai = setTimeout(() => vai("fechada"), 260); }
}
// o escritório avisa o clima: livre, ativo (gente trabalhando) ou reunião
export function humor(e) {
  if (e && e !== estado) { const antes = estado; estado = e; raiz.dataset.estado = e; if (e !== "livre" && antes === "livre") { M.s.v += 1.1; M.g.v += 120; faiscas(JW - 20, CY, 10); } anda(); }
  esf.estado = document.body.classList.contains("off") ? "dormindo" : estado === "livre" ? "idle" : estado === "reuniao" ? "speaking" : "thinking";
}
export function ligar(mudou, papel) {
  ws = new WebSocket("ws://127.0.0.1:8765/seelen/ws?s=" + __CHAVE__ + "&w=" + papel);
  ws.onopen = () => { espera = 800; document.body.classList.remove("off"); acao("area", [TAM[modo][1], TAM[modo][0]]); humor(); };
  ws.onmessage = e => {
    const m = JSON.parse(e.data);
    if (m.type === "hello") { st.estado = m.state; if (m.cor) esf.cor = m.cor; document.body.classList.remove("leve"); }
    else if (m.type === "state") st.estado = m.state;
    else if (m.type === "modo") esf.cor = m.cor;
    else if (m.type === "mouse") rato(!!m.v);
    else if (m.type === "leve") { document.body.classList.toggle("leve", !!m.v); esf.leve = !!m.v; if (m.v) vai("fechada"); }
    mudou(m);
  };
  ws.onclose = () => { st.estado = "off"; document.body.classList.add("off"); humor(); setTimeout(() => ligar(mudou, papel), espera); espera = Math.min(8000, espera * 1.6); };
}
document.querySelector(".c-fechada").classList.add("on");
// entrada: nasce pequena e cresce com mola, soltando faíscas (igual ao boot da ilha)
setTimeout(() => { M.w.a = TAM.fechada[0]; M.h.a = TAM.fechada[1]; M.r.a = TAM.fechada[2]; M.s.a = 1; faiscas(JW - 20, CY, 20); anda(); }, 300);
requestAnimationFrame(passo);
