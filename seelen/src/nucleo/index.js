import { widget, ligar, acao, esfera, st, ROTULO } from "../comum.js";
(async () => {
  const raiz = document.getElementById("nucleo"), rot = document.getElementById("rotulo");
  await widget.init({ saveAndRestoreLastRect: true });
  if (!localStorage.getItem("jarvis-nucleo-pos")) {
    const d = devicePixelRatio || 1, w = Math.round(320 * d), W = Math.round(screen.width * d), H = Math.round(screen.height * d);
    await widget.setPosition({ left: W - w - Math.round(30 * d), top: H - w - Math.round(90 * d), right: W - Math.round(30 * d), bottom: H - Math.round(90 * d) });
    localStorage.setItem("jarvis-nucleo-pos", "1");
  }
  const pinta = () => { rot.textContent = ROTULO[st.estado] || ""; raiz.dataset.estado = st.estado; raiz.style.setProperty("--cor", st.cor); };
  esfera(document.getElementById("esf")); ligar(pinta); pinta();
  let ini = null, arr = false;
  raiz.addEventListener("pointerdown", e => { ini = [e.screenX, e.screenY]; arr = false; });
  raiz.addEventListener("pointermove", e => { if (ini && !arr && Math.hypot(e.screenX - ini[0], e.screenY - ini[1]) > 6) { arr = true; widget.window.startDragging().catch(() => {}); } });
  raiz.addEventListener("pointerup", () => { if (ini && !arr) acao(st.estado === "dormindo" ? "wake" : ["speaking", "thinking"].includes(st.estado) ? "stop" : "talk"); ini = null; });
  await widget.ready();
})();
