/* Orbe de partículas do Jarvis — esfera 3D viva que reage ao estado e à voz.
   Uso: Orb(canvas, { state: () => "idle", level: () => 0..1 }) */
(function () {
  "use strict";
  const PALETTE = {
    gold: [184, 145, 58], goldLight: [216, 185, 104], blue: [47, 107, 255], red: [217, 74, 92], grey: [160, 165, 175],
  };
  const STATE_TINT = { idle: "gold", boot: "gold", speaking: "gold", thinking: "gold", listening: "blue", error: "red", offline: "grey" };

  function Orb(canvas, opts) {
    const ctx = canvas.getContext("2d");
    const getState = opts.state, getLevel = opts.level;
    const N = opts.count || (matchMedia("(max-width: 700px)").matches ? 900 : 1600);
    const DUST = Math.round(N * 0.12);
    const parts = [];
    const golden = Math.PI * (3 - Math.sqrt(5));
    for (let i = 0; i < N; i++) {
      // esfera de Fibonacci (distribuição uniforme)
      const y = 1 - (i / (N - 1)) * 2, r = Math.sqrt(1 - y * y), th = golden * i;
      const ring = i % 3; // anel para o modo "pensando"
      parts.push({
        x: Math.cos(th) * r, y, z: Math.sin(th) * r,
        ra: (i / N) * Math.PI * 2 * 7, ring, seed: Math.random() * 1000,
        blue: Math.random() < 0.1, size: 0.6 + Math.random() * 0.9,
        // nascimento: cada partícula explode do centro até um ponto distante e depois volta para a esfera
        burst: 1.4 + Math.random() * 1.1, delay: Math.random() * 0.35,
      });
    }
    const dust = Array.from({ length: DUST }, () => ({
      a: Math.random() * Math.PI * 2, r: 1.15 + Math.random() * 0.6, y: (Math.random() - 0.5) * 1.4,
      sp: (Math.random() - 0.5) * 0.15, s: 0.4 + Math.random() * 0.8, seed: Math.random() * 100,
    }));

    let W = 0, H = 0, dpr = 1;
    function resize() {
      dpr = Math.min(window.devicePixelRatio || 1, 2);
      const r = canvas.getBoundingClientRect();
      W = r.width; H = r.height;
      canvas.width = Math.max(1, W * dpr); canvas.height = Math.max(1, H * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    }
    window.addEventListener("resize", resize);
    resize();

    // estado suavizado
    let lv = 0, morphThink = 0, morphListen = 0, tint = PALETTE.gold.slice(), rotY = 0, pulse = 0;
    const T0 = performance.now();
    const INTRO = opts.intro ? 3.0 : 0;  // segundos do nascimento
    const easeBack = (x) => { x = Math.max(0, Math.min(1, x)); const c = 1.4; return 1 + (c + 1) * Math.pow(x - 1, 3) + c * Math.pow(x - 1, 2); };
    let introT = 0, last2 = performance.now();  // relógio da entrada: só avança com quadros desenhados
    const freeze = opts.freezeIntro;  // (teste) congela o nascimento num instante
    const ease = (x) => 1 - Math.pow(1 - Math.max(0, Math.min(1, x)), 3);
    let last = T0;

    // o laço nunca morre: um erro num quadro (ex.: Safari do iPhone) não congela a animação
    function frame(now) {
      requestAnimationFrame(frame);
      try { draw(now); } catch (e) { if (!frame.warned) { frame.warned = true; console.warn("orb", e); } }
    }
    function draw(now) {
      const dt = Math.min(0.05, (now - last) / 1000); last = now;
      introT = freeze != null ? freeze : Math.max(introT + Math.max(0, Math.min(0.15, (now - last2) / 1000)),
        (performance.now() - T0) / 1000 - 1.0);
      last2 = now;
      const t = (now - T0) / 1000;
      const rect = canvas.getBoundingClientRect();
      if (Math.abs(rect.width - W) > 0.5 || Math.abs(rect.height - H) > 0.5) resize();
      if (W < 2 || H < 2) return;
      const st = getState(), target = getLevel();
      lv += ((Number.isFinite(target) ? target : 0) - lv) * Math.min(1, Math.max(0, dt) * 12);
      if (!Number.isFinite(lv)) lv = 0;
      morphThink += ((st === "thinking" ? 1 : 0) - morphThink) * Math.min(1, dt * 3);
      morphListen += ((st === "listening" ? 1 : 0) - morphListen) * Math.min(1, dt * 4);
      const want = PALETTE[STATE_TINT[st] || "gold"];
      for (let k = 0; k < 3; k++) tint[k] += (want[k] - tint[k]) * Math.min(1, dt * 4);
      const speed = 0.12 + morphThink * 0.9 + lv * 0.4;
      rotY += dt * speed;
      pulse += dt * (1 + lv * 6);

      ctx.clearRect(0, 0, W, H);
      const dark = document.documentElement.dataset.theme === "dark";
      const cx = W / 2, cy = H / 2, R = Math.min(W, H) * 0.34 * (1 - morphListen * 0.12 + lv * 0.06);
      const tilt = 0.35 + Math.sin(t * 0.2) * 0.08;
      const cosY = Math.cos(rotY), sinY = Math.sin(rotY), cosX = Math.cos(tilt), sinX = Math.sin(tilt);
      const [tr, tg, tb] = tint.map(Math.round);

      // brilho de fundo
      const glowR = Math.max(1, Math.min(R * 1.9, Math.min(W, H) / 2 - 2));  // brilho nunca passa da borda
      const glow = ctx.createRadialGradient(cx, cy, 0, cx, cy, glowR);
      glow.addColorStop(0, `rgba(${tr},${tg},${tb},${0.1 + lv * 0.12})`);
      glow.addColorStop(0.5, `rgba(${tr},${tg},${tb},${0.03 + lv * 0.04})`);
      glow.addColorStop(1, `rgba(${tr},${tg},${tb},0)`);
      ctx.fillStyle = glow; ctx.beginPath(); ctx.arc(cx, cy, glowR, 0, 6.2832); ctx.fill();

      // poeira em órbita
      for (const d of dust) {
        d.a += d.sp * dt * (1 + morphThink * 3);
        const x = Math.cos(d.a) * d.r, z = Math.sin(d.a) * d.r, y = d.y + Math.sin(t * 0.5 + d.seed) * 0.05;
        const px = cx + x * R, py = cy + (y * cosX - z * sinX) * R;
        const a = 0.12 + 0.12 * Math.sin(t + d.seed);
        ctx.fillStyle = `rgba(${tr},${tg},${tb},${a})`;
        ctx.fillRect(px, py, d.s, d.s);
      }

      // partículas da esfera (no escuro, somam luz)
      // (sem "lighter": no Safari do iPhone ele é muito pesado e trava a animação)
      const amp = 0.035 + lv * 0.28 + morphListen * 0.02;
      for (const p of parts) {
        // posição na esfera, com ondas
        const n = Math.sin(p.x * 3.1 + t * 1.3 + p.seed) * Math.sin(p.y * 2.7 - t * 1.1) * Math.sin(p.z * 3.3 + t * 0.9);
        const wave = st === "speaking" ? Math.sin(pulse * 3 - (p.y + 1) * 4) * lv * 0.18 : 0;
        let s = 1 + n * amp + wave;
        let x = p.x * s, y = p.y * s, z = p.z * s;
        // modo pensando: partículas migram para três anéis inclinados
        if (morphThink > 0.01) {
          const ang = p.ra + t * (0.9 + p.ring * 0.35);
          const rr = 1.05 + p.ring * 0.12 + Math.sin(p.seed + t * 2) * 0.03;
          let rx = Math.cos(ang) * rr, ry = 0, rz = Math.sin(ang) * rr;
          const tiltR = [0.35, 1.25, 2.2][p.ring], c = Math.cos(tiltR), sn = Math.sin(tiltR);
          [ry, rz] = [ry * c - rz * sn, ry * sn + rz * c];
          x += (rx - x) * morphThink; y += (ry - y) * morphThink; z += (rz - z) * morphThink;
        }
        // ouvindo: leve sucção para o centro + respiração
        if (morphListen > 0.01) {
          const k = 1 - morphListen * (0.08 + 0.04 * Math.sin(t * 4 + p.seed));
          x *= k; y *= k; z *= k;
        }
        // entrada: cada partícula voa do seu ponto de partida até a esfera
        let fade = 1;
        if (INTRO && introT < INTRO + 0.5) {
          // 0.0–0.7 s: só o ponto de luz; 0.7–1.5 s: explosão; 1.5–3.0 s: volta com mola para a esfera
          const out = ease((introT - 0.7 - p.delay * 0.5) / 0.8);
          const back = easeBack((introT - 1.5 - p.delay) / 1.3);
          const bx = p.x * p.burst, by = p.y * p.burst, bz = p.z * p.burst;
          const ox = bx * out, oy = by * out, oz = bz * out;
          x = ox + (x - ox) * back; y = oy + (y - oy) * back; z = oz + (z - oz) * back;
          fade = Math.min(1, Math.max(0, (introT - 0.7) * 3)) * (0.55 + 0.45 * Math.min(1, back + 0.3));
        }
        // rotação 3D
        const x1 = x * cosY + z * sinY, z1 = -x * sinY + z * cosY;
        const y2 = y * cosX - z1 * sinX, z2 = y * sinX + z1 * cosX;
        const persp = 1 / Math.max(0.7, 1.9 - z2 * 0.55);
        const px = cx + x1 * R * persp * 1.6, py = cy + y2 * R * persp * 1.6;
        const depth = Math.max(0, Math.min(1, (z2 + 1.2) / 2.4)); // 0 atrás, 1 na frente
        const alpha = (dark ? 0.32 + depth * 0.68 : 0.22 + depth * 0.75) * fade;
        const scale = Math.max(0.7, Math.min(1.8, R / 95));
        const size = p.size * (0.45 + depth * 1.0) * scale * (1 + lv * 0.4);
        let col = p.blue && st !== "listening" ? PALETTE.blue : [tr, tg, tb];
        if (dark) col = [Math.min(255, col[0] + 55), Math.min(255, col[1] + 50), Math.min(255, col[2] + 35)];
        if (!(size > 0.05) || !Number.isFinite(px + py)) continue;
        // perto da borda a partícula some suave (sem corte reto formando um "quadrado")
        const edge = Math.min(px, W - px, py, H - py);
        if (edge < 2) continue;
        ctx.fillStyle = `rgba(${col[0]},${col[1]},${col[2]},${alpha * Math.min(1, edge / 40)})`;
        ctx.beginPath(); ctx.arc(px, py, size, 0, 6.2832); ctx.fill();
      }

      // nascimento: ponto de luz pulsando antes da explosão, e onda de choque quando a esfera se forma
      if (INTRO && introT < INTRO + 1.2) {
        if (introT < 1.0) {
          const k = Math.min(1, introT / 0.5) * (1 - Math.max(0, (introT - 0.7) / 0.3));
          const pr = R * (0.04 + 0.03 * Math.sin(introT * 18)) * (0.4 + k);
          const pg = ctx.createRadialGradient(cx, cy, 0, cx, cy, pr * 6);
          pg.addColorStop(0, `rgba(255,248,225,${k})`); pg.addColorStop(0.2, `rgba(${tr},${tg},${tb},${0.8 * k})`); pg.addColorStop(1, `rgba(${tr},${tg},${tb},0)`);
          ctx.fillStyle = pg; ctx.beginPath(); ctx.arc(cx, cy, pr * 6, 0, 6.2832); ctx.fill();
        }
        const w = (introT - 2.3) / 1.0;
        if (w > 0 && w < 1) {
          ctx.strokeStyle = `rgba(${tr},${tg},${tb},${0.5 * (1 - w)})`; ctx.lineWidth = 2 * (1 - w) + 0.5;
          ctx.beginPath(); ctx.arc(cx, cy, R * (0.3 + w * 1.6), 0, 6.2832); ctx.stroke();
          ctx.strokeStyle = `rgba(47,107,255,${0.25 * (1 - w)})`; ctx.lineWidth = 1;
          ctx.beginPath(); ctx.arc(cx, cy, R * (0.2 + w * 1.25), 0, 6.2832); ctx.stroke();
        }
      }
      // núcleo (acende quando a esfera se forma)
      const coreOn = INTRO ? ease((introT - 2.2) / 0.7) : 1;
      const core = R * (0.16 + lv * 0.1 + morphListen * 0.04) * coreOn;
      if (core < 0.5) return;
      const cg = ctx.createRadialGradient(cx, cy, 0, cx, cy, core * 2.2);
      cg.addColorStop(0, `rgba(255,250,236,${0.9})`);
      cg.addColorStop(0.25, `rgba(${tr},${tg},${tb},${0.55 + lv * 0.3})`);
      cg.addColorStop(1, `rgba(${tr},${tg},${tb},0)`);
      ctx.fillStyle = cg; ctx.beginPath(); ctx.arc(cx, cy, core * 2.2, 0, 6.2832); ctx.fill();

    }
    requestAnimationFrame(frame);
    return { resize };
  }
  window.Orb = Orb;
})();
