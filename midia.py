"""Mídia, volume e janela da ilha sem o Seelen: o que toca no PC (controles de mídia do Windows) e o volume da saída padrão."""
import asyncio
import base64
import os
import subprocess
import threading
import time

import config

ELECTRON = config.ROOT / "ilha_app" / "node_modules" / "electron" / "dist" / "electron.exe"
_sess = {}            # umid -> sessão do Windows
_lista = []           # o que a ilha recebe
_capas = {}           # (umid, título) -> data URL
_loop = None
_trava = threading.Lock()


def abre_ilha(log=print):
    """Abre a janela da ilha (Electron) se ainda não estiver aberta."""
    import ctypes
    if ctypes.windll.user32.FindWindowW(None, "Jarvis Ilha"):
        return
    if not ELECTRON.exists():
        log("[ilha] Electron não instalado em ilha_app")
        return
    subprocess.Popen([str(ELECTRON), str(config.ROOT / "ilha_app")], cwd=str(config.ROOT / "ilha_app"),
                     creationflags=0x08000000, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    log("[ilha] janela aberta")


def abre_mini(log=print):
    """Abre o mini escritório (canto inferior direito) se ainda não estiver aberto."""
    import ctypes
    if ctypes.windll.user32.FindWindowW(None, "Jarvis Escritório Mini") or not ELECTRON.exists():
        return
    subprocess.Popen([str(ELECTRON), str(config.ROOT / "escritorio_app")], cwd=str(config.ROOT / "escritorio_app"),
                     creationflags=0x08000000, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    log("[escritório] mini aberto")


# ---- mídia (Windows.Media.Control) ----
def _ns(td):
    return int(td.total_seconds() * 1e9) if td else 0


async def _capa(s, info):
    k = (s.source_app_user_model_id, info.title)
    if k in _capas:
        return _capas[k]
    url = ""
    try:
        from winrt.windows.storage.streams import DataReader
        if info.thumbnail:
            st = await info.thumbnail.open_read_async()
            n = st.size
            if 0 < n < 3_000_000:
                r = DataReader(st.get_input_stream_at(0))
                await r.load_async(n)
                buf = bytearray(n)
                r.read_bytes(buf)
                tipo = st.content_type or "image/jpeg"
                url = f"data:{tipo};base64," + base64.b64encode(bytes(buf)).decode()
    except Exception:
        pass
    if len(_capas) > 20:
        _capas.clear()
    _capas[k] = url
    return url


async def _le(mgr):
    atual = mgr.get_current_session()
    padrao = atual.source_app_user_model_id if atual else None
    l, sess = [], {}
    for s in mgr.get_sessions():
        try:
            info = await s.try_get_media_properties_async()
            pb, tl = s.get_playback_info(), s.get_timeline_properties()
            tocando = pb.playback_status == 4  # PLAYING
            pos = _ns(tl.position)
            if tocando and tl.last_updated_time:
                try:
                    from datetime import datetime, timezone
                    pos += int((datetime.now(timezone.utc) - tl.last_updated_time).total_seconds() * 1e9)
                except Exception:
                    pass
            fim = max(0, _ns(tl.end_time))  # ao vivo vem negativo
            umid = s.source_app_user_model_id
            sess[umid] = s
            l.append({"umid": umid, "title": info.title or "", "author": info.artist or "", "playing": tocando, "default": umid == padrao,
                      "timeline": {"position": max(0, min(pos, fim)) if fim else pos, "end": fim}, "thumbnail": await _capa(s, info)})
        except Exception:
            continue
    return l, sess


async def _vigia(manda):
    global _lista, _sess
    from winrt.windows.media.control import GlobalSystemMediaTransportControlsSessionManager as M
    mgr = await M.request_async()
    ultimo = None
    while True:
        try:
            l, s = await _le(mgr)
            with _trava:
                _lista, _sess = l, s
            chave = [(x["umid"], x["title"], x["playing"], x["default"], x["timeline"]["end"], x["timeline"]["position"] // 3_000_000_000) for x in l]
            if chave != ultimo:
                ultimo = chave
                manda("MediaSessions", l)
        except Exception:
            pass
        await asyncio.sleep(1.0)


async def _comando(cmd, args):
    s = _sess.get((args or {}).get("id")) or next(iter(_sess.values()), None)
    if not s:
        return None
    if cmd == "MediaTogglePlayPause":
        await s.try_toggle_play_pause_async()
    elif cmd == "MediaNext":
        await s.try_skip_next_async()
    elif cmd == "MediaPrev":
        await s.try_skip_previous_async()
    elif cmd == "MediaSeek":
        await s.try_change_playback_position_async(int(args.get("position", 0)) // 100)  # 100 ns
    return True


# ---- volume (saída padrão) ----
def _vol():
    from pycaw.pycaw import AudioUtilities
    return AudioUtilities.GetSpeakers().EndpointVolume


def volume():
    import comtypes
    comtypes.CoInitialize()
    try:
        return [[{"id": "padrao", "isDefaultMultimedia": True, "volume": round(_vol().GetMasterVolumeLevelScalar(), 3)}]]
    except Exception:
        return [[]]
    finally:
        comtypes.CoUninitialize()


def poe_volume(v):
    import comtypes
    comtypes.CoInitialize()
    try:
        _vol().SetMasterVolumeLevelScalar(max(0.0, min(1.0, float(v))), None)
    except Exception:
        pass
    finally:
        comtypes.CoUninitialize()


# ---- ligação com a ilha ----
class Ponte:
    def __init__(self, log):
        self.log, self.uis = log, set()
        self._vol_ult = None
        threading.Thread(target=self._roda, daemon=True).start()
        threading.Thread(target=self._vigia_volume, daemon=True).start()

    def _manda(self, ev, r):
        for ui in list(self.uis):
            try:
                ui.send({"type": "sys", "ev": ev, "r": r})
            except Exception:
                self.uis.discard(ui)

    def _roda(self):
        global _loop
        _loop = asyncio.new_event_loop()
        try:
            _loop.run_until_complete(_vigia(self._manda))
        except Exception as e:
            self.log(f"[ilha] mídia: {str(e)[:90]}")

    def _vigia_volume(self):
        while True:
            if self.uis:
                v = volume()
                if v != self._vol_ult:
                    self._vol_ult = v
                    self._manda("MediaOutputs", v)
            time.sleep(1.5)

    def pedido(self, arg, ui):
        """arg = [id, comando, args] vindo da ilha."""
        if not (isinstance(arg, list) and len(arg) == 3 and isinstance(arg[0], str) and isinstance(arg[1], str)):
            return
        pid, cmd, a = arg[0][:12], arg[1], arg[2] if isinstance(arg[2], dict) else {}
        self.uis.add(ui)
        r = None
        if cmd == "GetMediaSessions":
            with _trava:
                r = list(_lista)
        elif cmd == "GetMediaDevices":
            r = volume()
        elif cmd == "SetVolumeLevel":
            poe_volume(a.get("level", 0))
        elif cmd in ("MediaTogglePlayPause", "MediaNext", "MediaPrev", "MediaSeek") and _loop:
            try:
                r = asyncio.run_coroutine_threadsafe(_comando(cmd, a), _loop).result(4)
            except Exception:
                r = None
        ui.send({"type": "sys", "id": pid, "r": r})

    def sai(self, ui):
        self.uis.discard(ui)


_ponte = None


def ponte(log=print):
    global _ponte
    if _ponte is None:
        _ponte = Ponte(log)
    return _ponte
