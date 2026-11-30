"""Icona di OpenAmbient nell'area di notifica (vicino all'orologio) — solo Windows.

Le voci del menu non toccano la finestra direttamente: mettono un'azione nella coda dell'app,
che la esegue nel suo thread (tkinter non è sicuro tra thread diversi)."""
from __future__ import annotations

import sys

from i18n import t


class Tray:
    def __init__(self, app, icon_path: str, profiles: list[str]):
        self.app = app
        self.icon = None
        self.ok = False
        if sys.platform != "win32":
            return
        try:
            import pystray
            from PIL import Image
        except Exception:  # noqa: BLE001
            return
        q = app._ui_q.append
        item, menu = pystray.MenuItem, pystray.Menu

        def running(_=None):
            try:
                return app.engine.running
            except Exception:  # noqa: BLE001
                return False

        prof_items = [item(t(p), (lambda p=p: lambda _i, _it: q(lambda: app.activate_profile(p)))(),
                           checked=(lambda p=p: lambda _it: app.cfg.profile == p)(), radio=True)
                      for p in profiles]
        self.icon = pystray.Icon(
            "OpenAmbient", Image.open(icon_path), "OpenAmbient",
            menu(
                item(t("Apri OpenAmbient"), lambda _i, _it: q(app.show_window), default=True),
                item(lambda _it: t("■  Ferma") if running() else t("▶  Avvia"),
                     lambda _i, _it: q(app.toggle)),
                item(t("Profilo"), menu(*prof_items)),
                menu.SEPARATOR,
                item(t("Esci"), lambda _i, _it: q(app.quit_app)),
            ))
        try:
            self.icon.run_detached()
            self.ok = True
        except Exception:  # noqa: BLE001
            self.icon = None

    def refresh(self):
        if self.icon is not None:
            try:
                self.icon.update_menu()
            except Exception:  # noqa: BLE001
                pass

    def notify(self, text: str):
        if self.icon is not None:
            try:
                self.icon.notify(text, "OpenAmbient")
            except Exception:  # noqa: BLE001
                pass

    def stop(self):
        if self.icon is not None:
            try:
                self.icon.stop()
            except Exception:  # noqa: BLE001
                pass
            self.icon = None
