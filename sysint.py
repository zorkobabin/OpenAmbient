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
