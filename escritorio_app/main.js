// Ilha do escritório: pílula na borda direita, sempre por cima. Passou o mouse: abre o escritório em pixel art.
// O clique passa direto (só o movimento do mouse chega, para abrir/fechar). O servidor do Jarvis a mantém no topo.
const { app, BrowserWindow, screen } = require("electron");
const path = require("path");

app.disableHardwareAcceleration();
if (!app.requestSingleInstanceLock()) app.quit();

const W = 620, H = 420;
function lugar() {
  const a = screen.getPrimaryDisplay().workArea;
  return { x: a.x + a.width - W, y: Math.round(a.y + (a.height - H) / 2), width: W, height: H };
}
app.whenReady().then(() => {
  const win = new BrowserWindow({
    title: "Jarvis Escritório Mini", ...lugar(),
    frame: false, transparent: true, resizable: false, movable: false, skipTaskbar: true, hasShadow: false,
    alwaysOnTop: true, focusable: false, show: false, backgroundColor: "#00000000",
    webPreferences: { contextIsolation: true, sandbox: true, spellcheck: false, backgroundThrottling: false },
  });
  win.setAlwaysOnTop(true, "screen-saver");
  win.setIgnoreMouseEvents(true);
  win.on("page-title-updated", e => e.preventDefault());
  win.loadFile(path.join(__dirname, "web", "index.html"));
  win.once("ready-to-show", () => win.showInactive());
  screen.on("display-metrics-changed", () => win.setBounds(lugar()));
});
app.on("window-all-closed", () => app.quit());
