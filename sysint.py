"""OpenAmbient - integrazione con il sistema operativo (Windows e macOS).

- icona dell'app nella barra delle applicazioni / nel Dock
- avvio automatico all'accesso (Windows: chiave «Run» dell'utente · macOS: LaunchAgent · Linux: autostart)
"""
from __future__ import annotations

import os
import plistlib
import sys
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
        except Exception:  # noqa: BLE001
            pass
    _, alive = psutil.wait_procs(procs, timeout=timeout)
    for p in alive:
        try:
            p.kill()
        except Exception:  # noqa: BLE001
            pass
    return max(before, len(procs))
