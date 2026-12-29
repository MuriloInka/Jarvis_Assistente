/* J.A.R.V.I.S — app do celular. Fala com o Jarvis do PC por WebSocket. */
(() => {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const COLORS = { idle: "#b8913a", boot: "#b8913a", listening: "#2f6bff", thinking: "#d39b25", speaking: "#b8913a", error: "#d94a5c", offline: "#a7acb5" };
  const GOLD = "#b8913a", BLUE = "#2f6bff";
  const LABELS = { idle: "AGUARDANDO", boot: "INICIALIZANDO", listening: "OUVINDO", thinking: "PROCESSANDO", speaking: "FALANDO", error: "ERRO", offline: "PC OFFLINE" };

  // ---------- chave de pareamento ----------
  const params = new URLSearchParams(location.search);
  let KEY = params.get("k") || safeGet("jarvis_key");
  if (params.get("k")) safeSet("jarvis_key", params.get("k"));
  if (KEY) {
    // a chave vai junto pro ícone da tela inicial (no iPhone o app não vê a memória do Safari)
    if (!params.get("k")) history.replaceState(null, "", `${location.pathname}?k=${encodeURIComponent(KEY)}`);
    const mf = document.querySelector('link[rel="manifest"]');
    if (mf) mf.href = `manifest.webmanifest?k=${encodeURIComponent(KEY)}`;
  }
  function safeGet(k) { try { return localStorage.getItem(k); } catch { return null; } }
  function safeSet(k, v) { try { localStorage.setItem(k, v); } catch {} }

  // ---------- estado ----------
  let ws = null, state = "offline", level = 0, shownLevel = 0, connected = false;
  let handsfree = safeGet("jarvis_handsfree") === "1";
  let streaming = false, holding = false, tapListen = false, pressT = 0;
  let audioCtx = null, micNode = null, micStream = null, analyser = null;
  let playQueue = Promise.resolve(), playGen = 0, currentSources = [];
  let lastJarvis = "", greetOnOpen = false;

  // ---------- UI ----------
  function setState(s) {
    const prev = state;
    state = s;
    if (s === "speaking" && !holding && !handsfree) streaming = false;  // mic continua aberto, só para de enviar
    const c = COLORS[s] || COLORS.idle;
    document.documentElement.style.setProperty("--state", c);
    $("status").textContent = LABELS[s] || s.toUpperCase();
    $("stopBtn").classList.toggle("show", s === "speaking" || s === "thinking");
    if (tapListen && (s === "thinking" || s === "idle") && streaming && !handsfree && !holding) {
      stopStreaming();
      tapListen = false;
    }
    updateHint();
  }
  function updateHint() {
    const h = $("hint");
    if (!connected) h.textContent = "Sem conexão com o PC";
    else if (holding) h.textContent = "Solte quando terminar";
    else if (handsfree) h.textContent = "Diga “Jarvis”";
    else h.textContent = "Segure a esfera para falar";
  }
  function setConn(on, text) {
    connected = on;
    $("conn").className = "conn " + (on ? "on" : "off");
    $("connText").textContent = text;
    if (!on) setState("offline");
    updateHint();
  }
  let fadeT = null;
  function showYou(t) { $("you").textContent = t ? "“" + t + "”" : ""; $("you").classList.remove("fade"); }
  function showSaid(t) {
    $("said").textContent = t; $("said").classList.remove("fade");
    clearTimeout(fadeT);
    fadeT = setTimeout(() => { if (state === "idle") { $("said").classList.add("fade"); $("you").classList.add("fade"); } }, 14000);
  }
  function logMsg(who, text) {
    if (!text) return null;
    const d = document.createElement("div");
    d.className = "msg " + who;
    d.textContent = text;
    $("log").appendChild(d);
    $("log").scrollTop = $("log").scrollHeight;
    return d;
  }
  let curJarvisMsg = null;
  function toast(t) { const el = $("toast"); el.textContent = t; el.classList.add("show"); setTimeout(() => el.classList.remove("show"), 2600); }

  // ---------- reator ----------
  const cv = $("reactor"), cx2 = cv.getContext("2d");
  function resize() {
    const dpr = Math.min(window.devicePixelRatio || 1, 2.5);
    const r = cv.getBoundingClientRect();
    cv.width = r.width * dpr; cv.height = r.height * dpr;
    cx2.setTransform(dpr, 0, 0, dpr, 0, 0);
  }
  window.addEventListener("resize", resize);
  function hexA(hex, a) {
    const n = parseInt(hex.slice(1), 16);
    return `rgba(${n >> 16},${(n >> 8) & 255},${n & 255},${a})`;
  }
  const t0 = performance.now();
  function draw() {
    const W = cv.getBoundingClientRect().width, H = W, cx = W / 2, cy = H / 2, R = W * 0.46;
    const t = (performance.now() - t0) / 1000;
    const col = COLORS[state] || COLORS.idle;
    if (analyser && state === "speaking") {
      const buf = new Uint8Array(analyser.fftSize);
      analyser.getByteTimeDomainData(buf);
      let s = 0; for (const v of buf) { const x = (v - 128) / 128; s += x * x; }
      level = Math.min(1, Math.sqrt(s / buf.length) * 5);
    }
    shownLevel += (level - shownLevel) * 0.25;
    const lv = shownLevel;
    const active = state !== "idle" && state !== "offline";
    const breathe = 0.5 + 0.5 * Math.sin(t * (state === "thinking" ? 5 : 1.4));
    cx2.clearRect(0, 0, W, H);

    // halo
    const g = cx2.createRadialGradient(cx, cy, R * 0.05, cx, cy, R * 1.0);
    g.addColorStop(0, hexA(col, 0.16 + 0.2 * lv));
    g.addColorStop(0.45, hexA(col, 0.05 + 0.06 * lv));
    g.addColorStop(1, hexA(col, 0));
    cx2.fillStyle = g; cx2.beginPath(); cx2.arc(cx, cy, R, 0, Math.PI * 2); cx2.fill();

    cx2.save(); cx2.translate(cx, cy);
    cx2.shadowColor = hexA(col, 0.45); cx2.shadowBlur = 10;

    // anel externo com marcações
    cx2.rotate(t * 0.08);
    cx2.strokeStyle = hexA(GOLD, 0.5);
    for (let i = 0; i < 72; i++) {
      const a = (i / 72) * Math.PI * 2, long = i % 6 === 0;
      const r1 = R * 0.86, r2 = R * (long ? 0.8 : 0.83);
      cx2.lineWidth = long ? 2 : 1;
      cx2.beginPath(); cx2.moveTo(Math.cos(a) * r1, Math.sin(a) * r1); cx2.lineTo(Math.cos(a) * r2, Math.sin(a) * r2); cx2.stroke();
    }
    cx2.rotate(-t * 0.08);

    // arcos segmentados
    const rings = [[0.72, 3, -0.35, 5, 0.55], [0.62, 8, 0.6, 2.5, 0.75], [0.52, 1, -1.1, 1.5, 0.35]];
    for (const [rr, n, sp, w, al] of rings) {
      cx2.lineWidth = w; cx2.strokeStyle = hexA(rr === 0.62 ? col : GOLD, al);
      const base = t * sp, ext = (Math.PI * 2 / n) * 0.62;
      for (let k = 0; k < n; k++) {
        cx2.beginPath(); cx2.arc(0, 0, R * rr, base + k * (Math.PI * 2 / n), base + k * (Math.PI * 2 / n) + ext); cx2.stroke();
      }
    }
    // arco de processamento
    if (state === "thinking") {
      cx2.lineWidth = 4; cx2.strokeStyle = col;
      const a = t * 4; cx2.beginPath(); cx2.arc(0, 0, R * 0.67, a, a + 1.2); cx2.stroke();
      cx2.beginPath(); cx2.arc(0, 0, R * 0.67, a + Math.PI, a + Math.PI + 1.2); cx2.stroke();
    }
    // barras de áudio
    if (lv > 0.02 || state === "listening") {
      const n = 96, amp = state === "listening" ? Math.max(lv, 0.08) : lv;
      cx2.lineWidth = 2; cx2.strokeStyle = hexA(col, 0.9);
      for (let i = 0; i < n; i++) {
        const a = (i / n) * Math.PI * 2;
        const h = R * (0.03 + 0.16 * amp * (0.55 + 0.45 * Math.sin(t * 9 + i * 1.9) * Math.sin(t * 3.1 + i * 0.7)));
        const r1 = R * 0.9;
        cx2.beginPath(); cx2.moveTo(Math.cos(a) * r1, Math.sin(a) * r1);
        cx2.lineTo(Math.cos(a) * (r1 + h), Math.sin(a) * (r1 + h)); cx2.stroke();
      }
    }
    // núcleo
    const core = R * (0.2 + 0.16 * lv + (active ? 0 : 0.02 * breathe));
    const cg = cx2.createRadialGradient(0, 0, 0, 0, 0, core);
    cg.addColorStop(0, "#fffaf0"); cg.addColorStop(0.3, hexA(col, 0.95)); cg.addColorStop(1, hexA(col, 0.0));
    cx2.shadowBlur = 24; cx2.fillStyle = cg;
    cx2.beginPath(); cx2.arc(0, 0, core, 0, Math.PI * 2); cx2.fill();
    const solid = cx2.createRadialGradient(0, -core * .15, 0, 0, 0, core * .5);
    solid.addColorStop(0, "#fff6dc"); solid.addColorStop(1, col);
    cx2.fillStyle = solid; cx2.beginPath(); cx2.arc(0, 0, core * .46, 0, Math.PI * 2); cx2.fill();
    cx2.shadowBlur = 0; cx2.lineWidth = 1.5; cx2.strokeStyle = hexA(col, 0.8);
    cx2.beginPath(); cx2.arc(0, 0, R * 0.3 + lv * R * 0.05, 0, Math.PI * 2); cx2.stroke();
    cx2.restore();
    requestAnimationFrame(draw);
  }

  // ---------- áudio de saída ----------
  function ensureAudio() {
    if (!audioCtx) {
      audioCtx = new (window.AudioContext || window.webkitAudioContext)();
      analyser = audioCtx.createAnalyser(); analyser.fftSize = 512;
      const comp = audioCtx.createDynamicsCompressor();
      comp.threshold.value = -24; comp.knee.value = 20; comp.ratio.value = 4; comp.attack.value = 0.003; comp.release.value = 0.2;
      const gain = audioCtx.createGain(); gain.gain.value = 3.2;
      analyser.connect(comp); comp.connect(gain); gain.connect(audioCtx.destination);
    }
    if (audioCtx.state === "suspended") audioCtx.resume();
    return audioCtx;
  }
  function beep(kind) {
    return;  // sem bips (pedido do usuário)
    const ctx = ensureAudio();
    const f = { listen: 880, followup: 660, boot: 523 }[kind] || 880;
    const o = ctx.createOscillator(), g = ctx.createGain();
    o.type = "sine"; o.frequency.value = f;
    const now = ctx.currentTime, d = kind === "followup" ? 0.06 : 0.09, v = kind === "followup" ? 0.08 : 0.18;
    g.gain.setValueAtTime(0, now); g.gain.linearRampToValueAtTime(v, now + 0.01); g.gain.linearRampToValueAtTime(0, now + d);
    o.connect(g); g.connect(ctx.destination); o.start(now); o.stop(now + d + 0.02);
    if (navigator.vibrate && kind === "listen") navigator.vibrate(12);
  }
  let nextStart = 0;
  function playMp3(buf) {
    const gen = playGen, ctx = ensureAudio();
    playQueue = playQueue.then(async () => {
      if (gen !== playGen) return;
      let audio;
      try { audio = await ctx.decodeAudioData(buf.slice(0)); } catch { return; }
      if (gen !== playGen) return;
      const src = ctx.createBufferSource();
      src.buffer = audio; src.connect(analyser);
      const at = Math.max(ctx.currentTime + 0.02, nextStart);
      src.start(at); nextStart = at + audio.duration;
      currentSources.push(src);
      src.onended = () => { currentSources = currentSources.filter((x) => x !== src); if (!currentSources.length) level = 0; };
    });
  }
  function stopAudio() {
    playGen++; nextStart = 0;
    for (const s of currentSources) { try { s.stop(); } catch {} }
    currentSources = []; level = 0;
  }

  // ---------- microfone ----------
  const WORKLET = `
    class Down16k extends AudioWorkletProcessor {
      constructor() { super(); this.ratio = sampleRate / 16000; this.acc = 0; this.sum = 0; this.cnt = 0; this.buf = new Int16Array(1280); this.n = 0; }
      process(inputs) {
        const ch = inputs[0] && inputs[0][0]; if (!ch) return true;
        let sum = 0;
        for (let i = 0; i < ch.length; i++) {
          sum += ch[i] * ch[i];
          this.sum += ch[i]; this.cnt += 1;  // média da janela: evita distorção (aliasing)
          this.acc += 1;
          if (this.acc >= this.ratio) {
            this.acc -= this.ratio;
            const v = Math.max(-1, Math.min(1, this.sum / this.cnt));
            this.sum = 0; this.cnt = 0;
            this.buf[this.n++] = v * 32767;
            if (this.n === this.buf.length) { this.port.postMessage(this.buf.slice(0).buffer, []); this.n = 0; }
          }
        }
        this.port.postMessage({ rms: Math.sqrt(sum / ch.length) });
        return true;
      }
    }
    registerProcessor("down16k", Down16k);`;
  let workletLoaded = false;
  // No iPhone, microfone aberto = áudio em modo "ligação" (alto-falante de ouvido, baixo).
  // Então fechamos o microfone enquanto o Jarvis fala e reabrimos depois.
  function releaseMic() {
    streaming = false;
    if (micStream) micStream.getTracks().forEach((t) => t.stop());
    if (micNode) { try { micNode.disconnect(); } catch {} }
    micStream = null; micNode = null;
    try { if (navigator.audioSession) navigator.audioSession.type = "playback"; } catch {}
  }
  let micCtx = null;
  async function ensureMic() {
    try { if (navigator.audioSession) navigator.audioSession.type = "play-and-record"; } catch {}
    if (micNode) return true;
    ensureAudio();
    try {
      micStream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: false, autoGainControl: true, channelCount: 1 } });
    } catch (e) {
      toast("Preciso de acesso ao microfone"); return false;
    }
    const ctx = ensureAudio();
    if (ctx.state === "suspended") { try { await ctx.resume(); } catch {} }
    const url = URL.createObjectURL(new Blob([WORKLET], { type: "application/javascript" }));
    if (!workletLoaded) { await ctx.audioWorklet.addModule(url); workletLoaded = true; }
    const src = ctx.createMediaStreamSource(micStream);
    micNode = new AudioWorkletNode(ctx, "down16k");
    const mute = ctx.createGain(); mute.gain.value = 0;
    micNode.connect(mute); mute.connect(ctx.destination);  // mantém o Safari processando sem pular
    micNode.port.onmessage = (e) => {
      if (e.data instanceof ArrayBuffer) {
        if (streaming && ws && ws.readyState === 1) ws.send(e.data);
      } else if (streaming && state !== "speaking") {
        level = Math.min(1, e.data.rms * 9);
      }
    };
    src.connect(micNode);
    return true;
  }
  async function startStreaming() { if (await ensureMic()) streaming = true; }
  function stopStreaming() { if (handsfree) return; level = 0; streaming = false; }

  // ---------- conexão ----------
  let retry = 0, pingT = null;
  function connect() {
    if (!KEY) { $("pairOverlay").classList.add("open"); return; }
    const proto = location.protocol === "https:" ? "wss" : "ws";
    ws = new WebSocket(`${proto}://${location.host}/ws?k=${encodeURIComponent(KEY)}`);
    ws.binaryType = "arraybuffer";
    let pendingAudio = false;
    ws.onopen = () => {
      retry = 0; setConn(true, "conectado ao PC"); setState("idle");
      ws.send(JSON.stringify({ type: "handsfree", on: handsfree }));
      if (greetOnOpen) { greetOnOpen = false; setTimeout(() => send({ type: "greet" }), 2600); }
    };
    ws.onmessage = (ev) => {
      if (typeof ev.data !== "string") { if (pendingAudio) { playMp3(ev.data); pendingAudio = false; } return; }
      const m = JSON.parse(ev.data);
      switch (m.type) {
        case "state": setState(m.state); break;
        case "level": if (state !== "speaking") level = m.v; break;
        case "beep": beep(m.kind); break;
        case "audio": pendingAudio = true; break;
        case "stop_audio": stopAudio(); break;
        case "add":
          if (m.who === "you") { showYou(m.text); logMsg("you", m.text); curJarvisMsg = null; }
          else if (m.who === "jarvis") { lastJarvis = m.text; showSaid(m.text); curJarvisMsg = logMsg("jarvis", m.text || " "); }
          else logMsg("sys", m.text);
          break;
        case "append":
          lastJarvis += m.text; showSaid(lastJarvis.trim());
          if (curJarvisMsg) curJarvisMsg.textContent = lastJarvis.trim();
          break;
      }
    };
    ws.onclose = (e) => {
      if (e.code === 1008 || e.code === 4401) { $("pairOverlay").classList.add("open"); return; }
      setConn(false, "PC offline");
      const wait = Math.min(15000, 800 * 2 ** retry++);
      setTimeout(connect, wait);
    };
    ws.onerror = () => {};
  }
 
  function send(obj) { if (ws && ws.readyState === 1) ws.send(JSON.stringify(obj)); }

  // ---------- controles ----------
  const mic = $("mic");
  mic.addEventListener("pointerdown", async (e) => {
    e.preventDefault(); ensureAudio();
    if (!connected) { toast("PC offline"); return; }
    pressT = performance.now(); holding = true; mic.classList.add("held");
    stopAudio(); send({ type: "stop" });
    await startStreaming();
    send({ type: "talk" }); beep("listen"); updateHint();
  });
  const release = () => {
    if (!holding) return;
    holding = false; mic.classList.remove("held");
    const quick = performance.now() - pressT < 350;
    if (quick) { tapListen = true; } // toque rápido: escuta até você parar de falar
    else { send({ type: "release" }); stopStreaming(); }
    updateHint();
  };
  mic.addEventListener("pointerup", release);
  mic.addEventListener("pointercancel", release);
  mic.addEventListener("pointerleave", () => { if (holding && performance.now() - pressT > 350) release(); });

  function setHandsfree(on) {
    handsfree = on; safeSet("jarvis_handsfree", on ? "1" : "0");
    $("handsfree").classList.toggle("on", on); $("handsfree").setAttribute("aria-pressed", on);
    send({ type: "handsfree", on });
    if (on) startStreaming(); else if (!holding) { level = 0; streaming = false; }
    updateHint();
  }
  $("handsfree").addEventListener("click", () => { ensureAudio(); setHandsfree(!handsfree); });
  $("stopBtn").addEventListener("click", () => { stopAudio(); send({ type: "stop" }); });
  $("typeBtn").addEventListener("click", () => { $("typebar").classList.toggle("open"); if ($("typebar").classList.contains("open")) $("typeInput").focus(); });
  const sendText = () => {
    const v = $("typeInput").value.trim(); if (!v) return;
    ensureAudio(); stopAudio(); send({ type: "text", text: v }); $("typeInput").value = "";
  };
  $("typeSend").addEventListener("click", sendText);
  $("typeInput").addEventListener("keydown", (e) => { if (e.key === "Enter") sendText(); });
  $("historyBtn").addEventListener("click", () => $("sheet").classList.add("open"));
  $("closeSheet").addEventListener("click", () => $("sheet").classList.remove("open"));

  // ---------- notificações ----------
  function b64ToBytes(s) {
    const p = "=".repeat((4 - (s.length % 4)) % 4), b = atob((s + p).replace(/-/g, "+").replace(/_/g, "/"));
    return Uint8Array.from([...b].map((c) => c.charCodeAt(0)));
  }
  $("atalhoBtn").addEventListener("click", () => { location.href = "atalho.html?k=" + encodeURIComponent(KEY || ""); });
  $("notifyBtn").addEventListener("click", async () => {
    try {
      if (!("serviceWorker" in navigator) || !("PushManager" in window)) { toast("Instale o app na tela inicial primeiro"); return; }
      const perm = await Notification.requestPermission();
      if (perm !== "granted") { toast("Notificações bloqueadas"); return; }
      const info = await (await fetch(`/api/info?k=${encodeURIComponent(KEY)}`)).json();
      const reg = await navigator.serviceWorker.ready;
      const sub = await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: b64ToBytes(info.vapid) });
      await fetch(`/api/push?k=${encodeURIComponent(KEY)}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(sub) });
      toast("Notificações ativadas"); $("notifyBtn").textContent = "Notificações ativas";
    } catch (e) { toast("Não deu: " + e.message); }
  });


  // tema claro/escuro (lembra a escolha)
  (function () {
    const btn = document.getElementById("themeBtn");
    const meta = document.querySelector('meta[name="theme-color"]');
    const apply = (t) => {
      document.documentElement.dataset.theme = t;
      try { localStorage.setItem("jarvis_theme", t); } catch {}
      if (meta) meta.content = t === "dark" ? "#050608" : "#f3efe6";
      if (btn && btn.classList.contains("pill-btn")) btn.textContent = t === "dark" ? "Tema claro" : "Tema escuro";
    };
    apply(document.documentElement.dataset.theme || "dark");
    if (btn) btn.onclick = () => apply(document.documentElement.dataset.theme === "dark" ? "light" : "dark");
  })();
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) { if (!handsfree) releaseMic(); }
    else if (handsfree && connected) startStreaming();
  });

  // ---------- início ----------
  if ("serviceWorker" in navigator) navigator.serviceWorker.register("sw.js").catch(() => {});
  // orbe de partículas (o nível vem do áudio que toca ou do microfone)
  function currentLevel() {
    if (analyser && state === "speaking" && currentSources.length) {
      const buf = new Uint8Array(analyser.fftSize);
      analyser.getByteTimeDomainData(buf);
      let s2 = 0; for (const v of buf) { const x = (v - 128) / 128; s2 += x * x; }
      level = Math.min(1, Math.sqrt(s2 / buf.length) * 5);
    }
    return level;
  }
  const freezeIntro = params.get("ia") != null ? parseFloat(params.get("ia")) : null;
  Orb($("reactor"), { state: () => state, level: currentLevel, intro: true, freezeIntro });
  setHandsfreeUI();
  function setHandsfreeUI() { $("handsfree").classList.toggle("on", handsfree); }

  // Entrada: a esfera se forma, o nome aparece, conecta e o Jarvis cumprimenta.
  const autoListen = params.get("listen") === "1";
  document.body.classList.add("intro");
  setTimeout(() => document.body.classList.remove("intro"), 5400);
  greetOnOpen = true;
  if (KEY) connect();
  else $("pairOverlay").classList.add("open");
  if (handsfree || autoListen) {
    if (autoListen && !handsfree) setHandsfree(true); else startStreaming();
  }
  // o navegador só libera som depois de um toque: se a saudação chegou antes, toca no 1º toque
  const unlock = () => {
    ensureAudio();
    if (audioCtx && audioCtx.state === "running") {
      $("hint").classList.remove("tap");
      removeEventListener("pointerdown", unlock, true);
    }
  };
  addEventListener("pointerdown", unlock, true);
  try { ensureAudio(); } catch {}
  setTimeout(() => {
    if (audioCtx && audioCtx.state !== "running") { $("hint").textContent = "Toque para ouvir"; $("hint").classList.add("tap"); }
  }, 3400);
  $("pairBtn").addEventListener("click", () => {
    const v = $("pairInput").value.trim(), m = v.match(/[?&]k=([^&#\s]+)/);
    const k = m ? decodeURIComponent(m[1]) : v;
    if (k.length < 10) { toast("Chave inválida"); return; }
    safeSet("jarvis_key", k);
    location.replace(`${location.pathname}?k=${encodeURIComponent(k)}`);
  });
})();
