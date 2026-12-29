// Substitui @seelen-ui/lib e @tauri-apps/api na ilha: mídia, volume e avisos vêm do servidor do Jarvis (midia.py).
const nomes = l => Object.fromEntries(l.map(n => [n, n]));
export const SeelenCommand = nomes(["GetMediaSessions", "GetMediaDevices", "SetVolumeLevel", "MediaSeek", "MediaTogglePlayPause", "MediaNext", "MediaPrev", "GetNotifications", "NotificationsCloseAll"]);
export const SeelenEvent = nomes(["MediaSessions", "MediaOutputs", "Notifications"]);

const ouvintes = {}, espera = new Map();
let n = 0, envia = null;
// chamado pelo comum.js: quem manda as mensagens e o que chega do servidor
export function liga(fn) { envia = fn; }
export function recebe(m) {
  if (m.id && espera.has(m.id)) { espera.get(m.id)(m.r); espera.delete(m.id); }
  if (m.ev) (ouvintes[m.ev] || []).forEach(f => f({ payload: m.r }));
}
export function invoke(cmd, args) {
  if (cmd === "GetNotifications") return Promise.resolve([]);
  if (cmd === "NotificationsCloseAll") return Promise.resolve(null);
  return new Promise(ok => { const id = "c" + ++n; espera.set(id, ok); envia && envia("sys", [id, cmd, args || {}]); setTimeout(() => espera.delete(id) && ok(null), 4000); });
}
export function subscribe(ev, f) { (ouvintes[ev] = ouvintes[ev] || []).push(f); return Promise.resolve(() => {}); }
export const convertFileSrc = s => s || "";

// soltar arquivos na ilha
function arrasto(cb) {
  let fora;
  const ev = (type, e) => { e.preventDefault(); cb({ payload: { type, paths: type === "drop" ? [...e.dataTransfer.files].map(f => window.ilhaHost?.caminho(f)).filter(Boolean) : [] } }); };
  addEventListener("dragenter", e => { clearTimeout(fora); ev("enter", e); });
  addEventListener("dragover", e => { clearTimeout(fora); e.preventDefault(); });
  addEventListener("dragleave", e => { fora = setTimeout(() => cb({ payload: { type: "leave", paths: [] } }), 80); e.preventDefault(); });
  addEventListener("drop", e => ev("drop", e));
}
export const Widget = { self: { init: async () => {}, setPosition: async () => {}, ready: async () => {}, webview: { onDragDropEvent: arrasto } } };
