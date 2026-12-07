"""OpenAmbient - integrazione con il sistema operativo (Windows e macOS).

- icona dell'app nella barra delle applicazioni / nel Dock
- avvio automatico all'accesso (Windows: chiave «Run» dell'utente · macOS: LaunchAgent · Linux: autostart)
"""
from __future__ import annotations

import os
import plistlib
import sys
import threading
import time
from pathlib import Path

APP_ID = "ZoranPavlovic.OpenAmbient"
LABEL = "ch.zoranpavlovic.openambient"
IS_WIN = sys.platform == "win32"
IS_MAC = sys.platform == "darwin"


def set_app_id() -> None:
    """Windows: fa riconoscere OpenAmbient come app a sé, così la barra mostra la sua icona e non quella di Python.
    Va chiamata prima di creare la finestra."""
    if not IS_WIN:
        return
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
    except Exception:  # noqa: BLE001
        pass


def apply_icon(win, resource_path) -> None:
    """Imposta l'icona di una finestra (principale o di dialogo)."""
    try:
        if IS_WIN:
            win.iconbitmap(resource_path("openambient.ico"))
        else:
            from PIL import Image, ImageTk
            img = ImageTk.PhotoImage(Image.open(resource_path("openambient.png")), master=win)
            win.iconphoto(True, img)
            win._oa_icon = img            # evita che l'immagine venga liberata
    except Exception:  # noqa: BLE001
        pass


# --------------------------------------------------------------------------- avvio automatico

def launch_command() -> list[str]:
    """Comando che riapre OpenAmbient in modalità avvio automatico."""
    if getattr(sys, "frozen", False):
        return [sys.executable, "--autostart"]
    exe = sys.executable
    if IS_WIN and exe.lower().endswith("python.exe"):
        cand = exe[:-10] + "pythonw.exe"          # senza finestra del terminale
        if os.path.exists(cand):
            exe = cand
    return [exe, str(Path(__file__).resolve().with_name("app.py")), "--autostart"]


def _win_cmdline(args: list[str]) -> str:
    return " ".join(f'"{a}"' if " " in a or not a.startswith("--") else a for a in args)


_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def _mac_plist() -> Path:
    return Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"


def _linux_desktop() -> Path:
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "autostart" / "openambient.desktop"


def autostart_enabled() -> bool:
    try:
        if IS_WIN:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY) as k:
                winreg.QueryValueEx(k, "OpenAmbient")
            return True
        if IS_MAC:
            return _mac_plist().exists()
        return _linux_desktop().exists()
    except OSError:
        return False


def set_autostart(enabled: bool) -> None:
    """Attiva o disattiva l'avvio automatico per l'utente corrente (non servono permessi di amministratore)."""
    cmd = launch_command()
    if IS_WIN:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
            if enabled:
                winreg.SetValueEx(k, "OpenAmbient", 0, winreg.REG_SZ, _win_cmdline(cmd))
            else:
                try:
                    winreg.DeleteValue(k, "OpenAmbient")
                except FileNotFoundError:
                    pass
        return
    if IS_MAC:
        p = _mac_plist()
        if enabled:
            p.parent.mkdir(parents=True, exist_ok=True)
            with open(p, "wb") as f:
                plistlib.dump({"Label": LABEL, "ProgramArguments": cmd, "RunAtLoad": True,
                               "ProcessType": "Interactive"}, f)
        elif p.exists():
            p.unlink()
        return
    p = _linux_desktop()
    if enabled:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("[Desktop Entry]\nType=Application\nName=OpenAmbient\n"
                     f"Exec={' '.join(cmd)}\nX-GNOME-Autostart-enabled=true\n", encoding="utf-8")
    elif p.exists():
        p.unlink()


def refresh_autostart() -> None:
    """Se l'app è stata spostata in un'altra cartella, aggiorna il percorso salvato per l'avvio automatico."""
    if autostart_enabled():
        try:
            set_autostart(True)
        except OSError:
            pass


# --------------------------------------------------------------------------- una sola copia aperta

INSTANCE_PORT = 47613              # porta locale (solo 127.0.0.1) usata come «lucchetto» e per i comandi
COMMANDS = {b"SHOW", b"QUIT"}      # gli unici comandi accettati: mostra la finestra / chiudi


class InstanceLock:
    """Garantisce che OpenAmbient sia aperto una sola volta.
    Il lucchetto è una porta locale: si libera da solo anche se l'app si chiude in modo anomalo.
    Un secondo avvio può chiedere alla copia aperta di mostrarsi (SHOW) o di chiudersi (QUIT)."""

    def __init__(self):
        self.sock = None
        self.commands = []          # comandi ricevuti, letti dalla finestra principale

    def acquire(self, wait: float = 0.0) -> bool:
        import socket
        import threading
        import time
        end = time.monotonic() + wait
        while True:
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            if IS_WIN:
                s.setsockopt(socket.SOL_SOCKET, getattr(socket, "SO_EXCLUSIVEADDRUSE", -5), 1)
            else:
                # permette di riprendere la porta subito dopo la chiusura (resta impossibile averne due in ascolto)
                s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                s.bind(("127.0.0.1", INSTANCE_PORT))
                s.listen(4)
                self.sock = s
                threading.Thread(target=self._serve, daemon=True).start()
                return True
            except OSError:
                s.close()
                if time.monotonic() >= end:
                    return False
                time.sleep(0.25)

    def _serve(self):
        while self.sock is not None:
            try:
                conn, _ = self.sock.accept()
            except OSError:
                return
            try:
                conn.settimeout(1.0)
                cmd = conn.recv(16).strip()
                if cmd in COMMANDS:
                    self.commands.append(cmd.decode())
                    conn.sendall(b"OK")
                    conn.recv(1)        # aspetta che chiuda prima il client: la porta resta libera subito
            except OSError:
                pass
            finally:
                conn.close()

    def release(self):
        s, self.sock = self.sock, None
        if s is not None:
            try:
                s.close()
            except OSError:
                pass


def send_command(cmd: str, timeout: float = 1.5) -> bool:
    """Invia SHOW o QUIT alla copia di OpenAmbient già aperta."""
    import socket
    try:
        with socket.create_connection(("127.0.0.1", INSTANCE_PORT), timeout=timeout) as c:
            c.sendall(cmd.encode())
            c.settimeout(timeout)
            return c.recv(4) == b"OK"
    except OSError:
        return False


def _is_openambient(proc) -> bool:
    name = (proc.info.get("name") or "").lower()
    if name in ("openambient.exe", "openambient"):
        return True
    for arg in proc.info.get("cmdline") or []:
        if arg.lower().endswith("app.py"):
            path = arg
            if not os.path.isabs(path):
                try:
                    path = os.path.join(proc.cwd(), path)
                except Exception:  # noqa: BLE001
                    continue
            folder = os.path.dirname(path)
            if os.path.exists(os.path.join(folder, "core.py")) and os.path.exists(os.path.join(folder, "brands.py")):
                return True
    return False


def other_instances() -> list:
    """Altri processi di OpenAmbient in esecuzione (anche versioni vecchie, bloccate o nascoste)."""
    try:
        import psutil
    except ImportError:
        return []
    me = psutil.Process()
    skip = {me.pid} | {p.pid for p in me.parents()}      # il lanciatore del venv (Windows) è il nostro genitore
    found = []
    for p in psutil.process_iter(["pid", "name", "cmdline"]):
        try:
            if p.pid not in skip and _is_openambient(p):
                found.append(p)
        except Exception:  # noqa: BLE001
            continue
    return found


def close_instances(timeout: float = 3.0) -> int:
    """Chiude le altre copie: prima chiede gentilmente (salvano le impostazioni), poi le termina."""
    before = len(other_instances())
    send_command("QUIT")
    try:
        import psutil
    except ImportError:
        return before
    import time
    time.sleep(1.0)
    procs = other_instances()
    for p in procs:
        try:
            p.terminate()
        except Exception:  # noqa: BLE001  (es. copia aperta come amministratore: non possiamo chiuderla)
            pass
    # attesa una copia alla volta: se una non si lascia nemmeno osservare (Accesso negato) si va avanti
    deadline = time.time() + timeout
    for p in procs:
        try:
            p.wait(max(0.1, deadline - time.time()))
        except psutil.TimeoutExpired:
            try:
                p.kill()
                p.wait(1.0)
            except Exception:  # noqa: BLE001
                pass
        except Exception:  # noqa: BLE001  (AccessDenied, NoSuchProcess…)
            pass
    return max(before, len(procs))


# --------------------------------------------------------------------------- eventi del sistema
# Spegnimento, standby, blocco del PC e schermo spento: OpenAmbient li usa per spegnere le luci in dissolvenza.
#   eventi: "shutdown" · "sleep" · "resume" · "lock" · "unlock" · "display_off" · "display_on"

class SystemEvents:
    """Finestra invisibile di Windows che riceve gli avvisi di sistema. `callback(evento)` viene chiamato
    dal thread della finestra: per "shutdown" Windows aspetta che ritorni (le luci fanno in tempo a spegnersi)."""

    def __init__(self, callback, block_reason: str = "OpenAmbient"):
        self.callback = callback
        self.block_reason = block_reason
        self.hwnd = None
        self._done_shutdown = False
        self._thread = None
        if sys.platform == "win32":
            self._thread = threading.Thread(target=self._run_win, daemon=True, name="OpenAmbient-eventi")
            self._thread.start()

    def _fire(self, ev):
        try:
            self.callback(ev)
        except Exception:  # noqa: BLE001
            pass

    def _run_win(self):
        import ctypes
        from ctypes import wintypes as w

        user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
        LRESULT = ctypes.c_ssize_t
        WNDPROC = ctypes.WINFUNCTYPE(LRESULT, w.HWND, w.UINT, w.WPARAM, w.LPARAM)
        user32.DefWindowProcW.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPARAM]
        user32.DefWindowProcW.restype = LRESULT
        user32.CreateWindowExW.restype = w.HWND
        user32.CreateWindowExW.argtypes = [w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD, ctypes.c_int, ctypes.c_int,
                                           ctypes.c_int, ctypes.c_int, w.HWND, w.HMENU, w.HINSTANCE, w.LPVOID]
        user32.ShutdownBlockReasonCreate.argtypes = [w.HWND, w.LPCWSTR]
        user32.ShutdownBlockReasonDestroy.argtypes = [w.HWND]
        user32.RegisterPowerSettingNotification.argtypes = [w.HANDLE, ctypes.c_void_p, w.DWORD]
        user32.RegisterPowerSettingNotification.restype = w.HANDLE

        WM_QUERYENDSESSION, WM_POWERBROADCAST, WM_WTSSESSION_CHANGE = 0x0011, 0x0218, 0x02B1
        PBT_APMSUSPEND, PBT_APMRESUMESUSPEND, PBT_APMRESUMEAUTOMATIC, PBT_POWERSETTINGCHANGE = 4, 7, 0x12, 0x8013
        WTS_SESSION_LOCK, WTS_SESSION_UNLOCK = 7, 8

        class GUID(ctypes.Structure):
            _fields_ = [("a", w.DWORD), ("b", w.WORD), ("c", w.WORD), ("d", ctypes.c_ubyte * 8)]

        class PBS(ctypes.Structure):      # POWERBROADCAST_SETTING
            _fields_ = [("guid", GUID), ("length", w.DWORD), ("data", ctypes.c_ubyte * 4)]

        # GUID_CONSOLE_DISPLAY_STATE {6FE69556-704A-47A0-8F24-C28D936FDA47}: 0 spento, 1 acceso, 2 attenuato
        display_guid = GUID(0x6FE69556, 0x704A, 0x47A0, (ctypes.c_ubyte * 8)(0x8F, 0x24, 0xC2, 0x8D, 0x93, 0x6F,
                                                                              0xDA, 0x47))
        state = {"display": None, "resumed": 0.0}

        def proc(hwnd, msg, wparam, lparam):
            try:
                if msg == WM_QUERYENDSESSION:
                    if not self._done_shutdown:
                        self._done_shutdown = True
                        try:
                            user32.ShutdownBlockReasonCreate(hwnd, self.block_reason)
                        except Exception:  # noqa: BLE001
                            pass
                        self._fire("shutdown")
                        try:
                            user32.ShutdownBlockReasonDestroy(hwnd)
                        except Exception:  # noqa: BLE001
                            pass
                    return 1
                if msg == WM_POWERBROADCAST:
                    if wparam == PBT_APMSUSPEND:
                        self._fire("sleep")
                    elif wparam in (PBT_APMRESUMESUSPEND, PBT_APMRESUMEAUTOMATIC):
                        now = time.monotonic()
                        if now - state["resumed"] > 5:       # Windows manda spesso entrambi gli avvisi
                            state["resumed"] = now
                            self._fire("resume")
                    elif wparam == PBT_POWERSETTINGCHANGE and lparam:
                        s = PBS.from_address(lparam)
                        on = s.data[0] != 0
                        if state["display"] is not None and on != state["display"]:
                            self._fire("display_on" if on else "display_off")
                        state["display"] = on
                    return 1
                if msg == WM_WTSSESSION_CHANGE:
                    if wparam == WTS_SESSION_LOCK:
                        self._fire("lock")
                    elif wparam == WTS_SESSION_UNLOCK:
                        self._fire("unlock")
                    return 0
            except Exception:  # noqa: BLE001
                pass
            return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

        self._proc = WNDPROC(proc)        # tenuto in vita: Windows lo richiama finché la finestra esiste

        class WNDCLASS(ctypes.Structure):
            _fields_ = [("style", w.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int),
                        ("cbWndExtra", ctypes.c_int), ("hInstance", w.HINSTANCE), ("hIcon", w.HICON),
                        ("hCursor", w.HANDLE), ("hbrBackground", w.HBRUSH), ("lpszMenuName", w.LPCWSTR),
                        ("lpszClassName", w.LPCWSTR)]

        kernel32.GetModuleHandleW.restype = w.HINSTANCE
        hinst = kernel32.GetModuleHandleW(None)
        wc = WNDCLASS()
        wc.lpfnWndProc = self._proc
        wc.hInstance = hinst
        wc.lpszClassName = "OpenAmbientSystemEvents"
        user32.RegisterClassW.argtypes = [ctypes.POINTER(WNDCLASS)]
        user32.RegisterClassW(ctypes.byref(wc))
        user32.GetMessageW.argtypes = [ctypes.POINTER(w.MSG), w.HWND, w.UINT, w.UINT]
        user32.TranslateMessage.argtypes = [ctypes.POINTER(w.MSG)]
        user32.DispatchMessageW.argtypes = [ctypes.POINTER(w.MSG)]
        # finestra normale ma mai mostrata: solo le finestre "vere" ricevono l'avviso di spegnimento
        self.hwnd = user32.CreateWindowExW(0, wc.lpszClassName, "OpenAmbient", 0, 0, 0, 0, 0,
                                           None, None, hinst, None)
        if not self.hwnd:
            return
        try:
            wts = ctypes.windll.wtsapi32
            wts.WTSRegisterSessionNotification.argtypes = [w.HWND, w.DWORD]
            wts.WTSRegisterSessionNotification(self.hwnd, 0)   # blocco / sblocco
        except Exception:  # noqa: BLE001
            pass
        try:
            user32.RegisterPowerSettingNotification(self.hwnd, ctypes.byref(display_guid), 0)
        except Exception:  # noqa: BLE001
            pass
        msg = w.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))
