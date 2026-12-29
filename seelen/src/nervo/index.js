import { widget, ligar, acao, esfera, st, ROTULO } from "../comum.js";
(async () => {
  const raiz = document.getElementById("nervo"), $ = i => document.getElementById(i);
  await widget.init({ autoSizeByContent: raiz });
  const pinta = () => {
    $("est").textContent = ROTULO[st.estado] || ""; $("modo").textContent = st.modo && st.modo !== "normal" ? "Modo " + st.modo : ""; raiz.style.setProperty("--cor", st.cor);
    $("dorme").textContent = st.estado === "dormindo" ? "Acordar" : "Dormir";
    const f = $("falas"); f.replaceChildren(...st.falas.slice(-3).map(([q, t]) => { const p = document.createElement("p"); p.className = q; p.textContent = t.slice(0, 260); return p; })); f.scrollTop = 9999;
  };
  esfera($("esf"), 260); ligar(pinta); pinta();
  $("fala").onclick = () => acao(st.estado === "dormindo" ? "wake" : "talk"); $("para").onclick = () => acao("stop");
  $("dorme").onclick = () => acao(st.estado === "dormindo" ? "wake" : "sleep");
  await widget.ready();
})();
