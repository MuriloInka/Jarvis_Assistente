// Só entrega o caminho dos arquivos soltos na ilha (nada mais do Node chega na página).
const { contextBridge, ipcRenderer, webUtils } = require("electron");
contextBridge.exposeInMainWorld("ilhaHost", { atalho: f => { ipcRenderer.on("atalho", () => f()); }, caminho: f => { try { return webUtils.getPathForFile(f); } catch { return ""; } } });
