// Ilha do Jarvis sem o Seelen: uma janela transparente no topo da tela (o resto do Windows fica como é).
// O servidor do Jarvis cuida do resto pela janela "Jarvis Ilha" (clique passa por fora, some em tela cheia).
const { app, BrowserWindow, globalShortcut, screen } = require("electron");
const path = require("path");

// janela transparente com GPU copia cada quadro da placa de volta para a CPU: sem ela fica bem mais leve
app.disableHardwareAcceleration();
app.commandLine.appendSwitch("disable-renderer-backgrounding");
app.commandLine.appendSwitch("disable-background-timer-throttling");
if (!app.requestSingleInstanceLock()) app.quit();

app.whenReady().then(() => {
  const d = screen.getPrimaryDisplay();
  const W = 860, H = 520;
  const win = new BrowserWindow({
    title: "Jarvis Ilha", width: W, height: H, x: Math.round(d.bounds.x + (d.bounds.width - W) / 2), y: d.bounds.y,
    frame: false, transparent: true, resizable: false, movable: false, skipTaskbar: true, hasShadow: false,
    alwaysOnTop: true, focusable: true, show: false, backgroundColor: "#00000000",
    webPreferences: { preload: path.join(__dirname, "preload.js"), contextIsolation: true, sandbox: false, backgroundThrottling: false, spellcheck: false },
  });
  win.setAlwaysOnTop(true, "screen-saver");
  win.on("page-title-updated", e => e.preventDefault());
  win.loadFile(path.join(__dirname, "web", "index.html"));
  win.once("ready-to-show", () => win.showInactive());
  // perguntar digitando, de qualquer programa (quem traz e devolve o foco do teclado é o servidor, em _ilha)
  globalShortcut.register("Control+Alt+J", () => win.webContents.send("atalho"));
  // se a tela mudar (resolução, monitor), volta para o centro do topo
  screen.on("display-metrics-changed", () => { const b = screen.getPrimaryDisplay().bounds; win.setBounds({ x: Math.round(b.x + (b.width - W) / 2), y: b.y, width: W, height: H }); });
});
app.on("will-quit", () => globalShortcut.unregisterAll());
app.on("window-all-closed", () => app.quit());
