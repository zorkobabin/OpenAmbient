"""OpenAmbient - interfaccia grafica.
Un progetto di Zoran Pavlovic. Licenza GPL-3.0."""
from __future__ import annotations

import i18n
from i18n import t
import socket
import sys
import threading
import time

import customtkinter as ctk

import brands
import core
import sysint
from core import CENTER_MODES, LAYOUTS, ZONES, DeviceConfig

APP_NAME = "OpenAmbient"
APP_VERSION = "1.8.3"
AUTOSTART_DELAY_MS = 8000          # all'accensione: attesa prima di accendere le luci (rete e programmi pronti)
AUTHOR = "Zoran Pavlovic"

# ----------------------------------------------------------------------------- tema neon
BG = "#07070d"          # sfondo finestra
PANEL = "#0f0f1a"       # pannelli
CARD = "#141424"        # schede luci
CARD_HI = "#1b1b30"
LINE = "#26263f"        # bordi spenti
TEXT = "#e6e6f5"
MUTED = "#7c7c9e"
CYAN = "#00f0ff"
MAGENTA = "#ff2a6d"
VIOLET = "#a855f7"
YELLOW = "#f9f871"
AMBER = "#ff9f1c"
GREEN = "#39ff88"

PROFILE_COLORS = {"Cinema": MAGENTA, "Gaming": CYAN, "Musica": VIOLET, "Lavoro": YELLOW, "Relax": AMBER}



def _tab_set(self, name):
    """Come CTkTabview.set, ma il riordino ritardato non nasconde la scheda scelta subito dopo."""
    if name not in self._tab_dict:
        raise ValueError(f"CTkTabview has no tab named '{name}'")
    self._current_name = name
    self._segmented_button.set(name)
    self._set_grid_current_tab()
    self.after(100, lambda: self._grid_forget_all_tabs(exclude_name=self._current_name))


ctk.CTkTabview.set = _tab_set
ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("dark-blue")



def kind_label(kind):
    return t(brands.KIND_LABELS.get(kind, kind))


def kind_short(kind):
    return kind_label(kind).replace("PC · ", "").split(" (")[0]


def labeled_option(master, values, current, on_pick, width=140, color=CYAN):
    """Menu a tendina che mostra le etichette tradotte ma salva il valore interno."""
    to_val = {t(v): v for v in values}
    m = option(master, list(to_val), lambda lbl: on_pick(to_val[lbl]), width, color)
    m.set(t(current) if current in values else t(values[0]))
    return m
SEGMENT_KINDS = {"govee", "wled", "openrgb", "asus", "corsair"}


_ICON_CACHE = {}


def icon_img(name, color=CYAN, size=36):
    """Icona della libreria (icons/<nome>.png) colorata nel colore richiesto."""
    key = (name, color, size)
    if key not in _ICON_CACHE:
        from PIL import Image
        try:
            base = Image.open(core.resource_path(f"icons/{name}.png")).convert("RGBA")
        except OSError:
            base = Image.new("RGBA", (96, 96), (0, 0, 0, 0))
        tinted = Image.new("RGBA", base.size, color)
        tinted.putalpha(base.getchannel("A"))
        _ICON_CACHE[key] = ctk.CTkImage(light_image=tinted, dark_image=tinted, size=(size, size))
    return _ICON_CACHE[key]


if sys.platform == "win32":
    _FONT, _MONO = "Segoe UI", "Consolas"
elif sys.platform == "darwin":
    _FONT, _MONO = "Helvetica Neue", "Menlo"
else:
    _FONT, _MONO = "DejaVu Sans", "DejaVu Sans Mono"


def font(size=13, weight="normal", mono=False):
    return ctk.CTkFont(family=_MONO if mono else _FONT, size=size, weight=weight)


def hexcolor(rgb) -> str:
    r, g, b = (max(0, min(255, int(c))) for c in rgb)
    return f"#{r:02x}{g:02x}{b:02x}"


def dim(hexc, k=0.25):
    """Versione scura di un colore neon (per il riempimento dei pulsanti)."""
    r, g, b = (int(hexc[i:i + 2], 16) for i in (1, 3, 5))
    return hexcolor((r * k, g * k, b * k))


def neon_button(master, text, command, color=CYAN, width=120, height=34, filled=False, **kw):
    return ctk.CTkButton(master, text=text, command=command, width=width, height=height, corner_radius=6,
                         border_width=1, border_color=color, fg_color=color if filled else dim(color, 0.18),
                         hover_color=dim(color, 0.4) if not filled else dim(color, 0.75),
                         text_color=BG if filled else color, font=font(13, "bold"), **kw)


def ghost_button(master, text, command, width=100, height=30, color=MUTED):
    return ctk.CTkButton(master, text=text, command=command, width=width, height=height, corner_radius=6,
                         border_width=1, border_color=LINE, fg_color="transparent", hover_color=CARD_HI,
                         text_color=color, font=font(12))


def option(master, values, command, width=140, color=CYAN):
    return ctk.CTkOptionMenu(master, values=values, command=command, width=width, height=28, corner_radius=6,
                             fg_color=PANEL, button_color=dim(color, 0.35), button_hover_color=dim(color, 0.55),
                             dropdown_fg_color=PANEL, dropdown_hover_color=CARD_HI, text_color=TEXT,
                             dropdown_text_color=TEXT, font=font(12))


def neon_switch(master, text, value, command, color=CYAN):
    sw = ctk.CTkSwitch(master, text=text, progress_color=color, button_color=TEXT, button_hover_color=color,
                       fg_color=LINE, text_color=TEXT, font=font(12))
    if value:
        sw.select()
    sw.configure(command=lambda: command(bool(sw.get())))
    return sw


PC_DEVICE_KINDS = {"openrgb", "bequiet", "asus", "razer", "logitech", "corsair"}


def is_pc_device(d) -> bool:
    """Luci del computer (periferiche, RAM, ventole…) invece che della stanza."""
    return d.kind in PC_DEVICE_KINDS or d.ip == "local"


class Toast(ctk.CTkFrame):
    """Avviso che compare in basso e sparisce da solo."""

    def __init__(self, master):
        super().__init__(master, corner_radius=12, fg_color=CARD_HI, border_width=1, border_color=CYAN)
        self.lbl = ctk.CTkLabel(self, text="", text_color=TEXT, font=font(12, "bold"), wraplength=560,
                                justify="left")
        self.lbl.pack(padx=16, pady=9)
        self._job = None

    def show(self, text, color=CYAN, ms=3500):
        self.lbl.configure(text=text)
        self.configure(border_color=color)
        self.place(relx=0.5, rely=1.0, y=-54, anchor="s")
        self.lift()
        if self._job:
            self.after_cancel(self._job)
        self._job = self.after(ms, self.hide)

    def hide(self):
        self._job = None
        self.place_forget()


class PowerToggle(ctk.CTkButton):
    """Interruttore ON/OFF a pillola per accendere e spegnere una luce."""

    def __init__(self, master, value: bool, command, width=78, height=30):
        super().__init__(master, text="", width=width, height=height, corner_radius=height // 2, border_width=2,
                         border_spacing=0, font=font(12, "bold", mono=True), command=self._click)
        self._cmd = command
        self.set(value)

    def set(self, value: bool):
        self.value = bool(value)
        if self.value:
            self.configure(text="●  ON", fg_color=dim(GREEN, 0.22), hover_color=dim(GREEN, 0.32),
                           border_color=GREEN, text_color=GREEN)
        else:
            self.configure(text="○  OFF", fg_color=PANEL, hover_color=CARD_HI, border_color=LINE,
                           text_color=MUTED)

    def _click(self):
        self.set(not self.value)
        self._cmd(self.value)


def hint(master, text, size=11, wrap=700):
    return ctk.CTkLabel(master, text=text, text_color=MUTED, font=font(size), anchor="w",
                        wraplength=wrap, justify="left")


class CircleButton(ctk.CTkFrame):
    """Pulsante perfettamente rotondo (icona al centro). Quando è attivo ha un anello luminoso
    che «respira» piano, così il profilo selezionato si vede a colpo d'occhio."""

    RING = 8                 # spazio tra il cerchio e l'anello
    PULSE_MS = 60

    def __init__(self, master, text, command, color=CYAN, size=58, icon_size=22, ring=True):
        self.ring = ring                    # False: semplice pulsante tondo (es. 🔍 e + nella scheda Luci)
        outer = size + 2 * self.RING if ring else size
        super().__init__(master, width=outer, height=outer, corner_radius=outer // 2, fg_color="transparent",
                         border_width=3 if ring else 0, border_color=BG)
        self.pack_propagate(False)
        self.grid_propagate(False)
        self.color, self.command, self.active = color, command, False
        self._pulsing = False
        self._phase = 0.0
        self.inner = ctk.CTkFrame(self, width=size, height=size, corner_radius=size // 2,
                                  fg_color=dim(color, 0.16 if ring else 0.22), border_width=0)
        self.inner.place(relx=0.5, rely=0.5, anchor="center")
        self.lbl = ctk.CTkLabel(self.inner, text=text, text_color=dim(color, 0.75) if ring else color,
                                font=ctk.CTkFont(size=icon_size, weight="bold"), fg_color="transparent")
        self.lbl.place(relx=0.5, rely=0.5, anchor="center")
        for w in (self, self.inner, self.lbl):
            w.bind("<Button-1>", lambda e: self.command())
            w.bind("<Enter>", lambda e: self._paint(hover=True))
            w.bind("<Leave>", lambda e: self._paint())
            w.configure(cursor="hand2")

    def set_active(self, active):
        self.active = active
        self._paint()
        if active and self.ring and not self._pulsing:
            self._pulsing = True
            self._pulse()

    def _paint(self, hover=False):
        if self.active:
            self.inner.configure(fg_color=self.color if not hover else dim(self.color, 0.85))
            self.lbl.configure(text_color=BG)
        elif not self.ring:
            self.inner.configure(fg_color=dim(self.color, 0.45 if hover else 0.22))
            self.lbl.configure(text_color=self.color)
        else:
            self.inner.configure(fg_color=dim(self.color, 0.4 if hover else 0.16))
            self.lbl.configure(text_color=self.color if hover else dim(self.color, 0.75))
            self.configure(border_color=dim(self.color, 0.3) if hover else BG)

    def _pulse(self):
        """Anello che si illumina e si attenua lentamente (~2 s per ciclo) finché il profilo è attivo."""
        if not self.active or not self.winfo_exists():
            self._pulsing = False
            if self.winfo_exists():
                self.configure(border_color=BG)
            return
        import math
        self._phase = (self._phase + self.PULSE_MS / 2000.0) % 1.0
        k = 0.55 + 0.45 * (0.5 + 0.5 * math.sin(self._phase * 2 * math.pi))
        self.configure(border_color=dim(self.color, k))
        self.after(self.PULSE_MS, self._pulse)


class Slider(ctk.CTkFrame):
    """Slider neon con etichetta, valore e spiegazione opzionale."""

    def __init__(self, master, label, from_, to, value, on_change, steps=None, fmt="{:.0f}", color=CYAN,
                 help_text=None):
        super().__init__(master, fg_color="transparent")
        self.fmt, self.on_change = fmt, on_change
        self.columnconfigure(1, weight=1)
        ctk.CTkLabel(self, text=label, width=160, anchor="w", text_color=TEXT, font=font(12)).grid(
            row=0, column=0, sticky="w")
        self.slider = ctk.CTkSlider(self, from_=from_, to=to, number_of_steps=steps, command=self._changed,
                                    progress_color=color, button_color=color, button_hover_color=TEXT,
                                    fg_color=LINE, height=14)
        self.slider.set(value)
        self.slider.grid(row=0, column=1, sticky="ew", padx=8)
        self.val = ctk.CTkLabel(self, text=fmt.format(value), width=46, anchor="e", text_color=color,
                                font=font(12, "bold", mono=True))
        self.val.grid(row=0, column=2)
        if help_text:
            hint(self, help_text, 10).grid(row=1, column=0, columnspan=3, sticky="w", pady=(0, 2))

    def _changed(self, v):
        self.val.configure(text=self.fmt.format(v))
        self.on_change(v)


# ============================================================================ scheda luce

class DeviceCard(ctk.CTkFrame):
    def __init__(self, master, app: "App", dev: DeviceConfig):
        super().__init__(master, corner_radius=10, fg_color=CARD, border_width=1, border_color=LINE)
        self.app, self.dev = app, dev
        self.columnconfigure(0, weight=1)
        self.adv_open = False

        # --- intestazione: anteprima, nome, tipo, attiva, test
        top = ctk.CTkFrame(self, fg_color="transparent")
        top.grid(row=0, column=0, sticky="ew", padx=12, pady=(10, 4))
        top.columnconfigure(2, weight=1)
        sw = ctk.CTkFrame(top, fg_color="transparent")
        sw.grid(row=0, column=0, rowspan=2, padx=(0, 12))
        self.sw_screen = ctk.CTkFrame(sw, width=18, height=18, corner_radius=9, fg_color=LINE)
        self.sw_screen.grid(row=0, column=0, padx=2)
        self.sw_light = ctk.CTkFrame(sw, width=30, height=30, corner_radius=15, fg_color=LINE,
                                     border_width=2, border_color=LINE)
        self.sw_light.grid(row=0, column=1, padx=2)

        self.name = ctk.CTkEntry(top, width=230, height=28, fg_color="transparent", border_width=0,
                                 text_color=TEXT, font=font(14, "bold"))
        self.name.insert(0, dev.name or dev.ip)
        self.name.bind("<FocusOut>", lambda e: self._set("name", self.name.get()))
        self.name.grid(row=0, column=1, sticky="w")
        where = t("questo PC") if dev.ip == "local" else (dev.url or dev.ip)
        kind = kind_short(dev.kind)
        ctk.CTkLabel(top, text=f"{kind.upper()}  ·  {where}", text_color=MUTED, font=font(10, mono=True)).grid(
            row=1, column=1, sticky="w", padx=6)
        PowerToggle(top, dev.enabled, lambda v: self.app.set_device_enabled(self.dev, v)).grid(row=0, column=3, padx=4)
        neon_button(top, "TEST", self._test, CYAN, width=64, height=28).grid(row=0, column=4, padx=4)

        # --- regolazioni essenziali
        body = ctk.CTkFrame(self, fg_color="transparent")
        body.grid(row=1, column=0, sticky="ew", padx=12, pady=(0, 10))
        body.columnconfigure(0, weight=1)
        Slider(body, t("Intensità"), 1, 100, dev.intensity, lambda v: self._set("intensity", int(v)), 99).grid(
            row=0, column=0, sticky="ew", pady=2)
        Slider(body, t("Morbidezza"), 0, 0.95, dev.smoothing, lambda v: self._set("smoothing", float(v)), 19,
               "{:.2f}", MAGENTA).grid(row=1, column=0, sticky="ew", pady=2)
        zr = ctk.CTkFrame(body, fg_color="transparent")
        zr.grid(row=2, column=0, sticky="ew", pady=(4, 2))
        ctk.CTkLabel(zr, text=t("Zona schermo"), width=160, anchor="w", text_color=TEXT, font=font(12)).pack(side="left")
        z = labeled_option(zr, ZONES, dev.zone, lambda v: self._set("zone", v), 130)
        z.pack(side="left", padx=8)
        self.adv_btn = ghost_button(zr, t("Avanzate  ▾"), self.toggle_adv, 110, 28)
        self.adv_btn.pack(side="right")

        # --- avanzate (nascoste)
        self.adv = ctk.CTkFrame(self, fg_color=PANEL, corner_radius=8, border_width=1, border_color=LINE)
        self.adv.columnconfigure(0, weight=1)
        self._build_adv()

    def _build_adv(self):
        a, dev = self.adv, self.dev
        r = 0

        def add(w, pady=2):
            nonlocal r
            w.grid(row=r, column=0, sticky="ew", padx=10, pady=pady)
            r += 1

        add(Slider(a, t("Intensità minima"), 1, 100, dev.min_intensity, lambda v: self._set("min_intensity", int(v)),
                   99, help_text=t("Luce che resta nelle scene scure.")), (8, 2))
        dk = ctk.CTkFrame(a, fg_color="transparent")
        ctk.CTkLabel(dk, text=t("Con schermo nero"), width=160, anchor="w", text_color=TEXT, font=font(12)).pack(side="left")
        to_key = {t(l): k for k, l in core.DARK_MODES.items()}
        dm = option(dk, list(to_key), lambda v: self._set("dark", to_key[v]), 150)
        dm.set(t(core.DARK_MODES.get(dev.dark, "Ultimo colore")))
        dm.pack(side="left", padx=8)
        add(dk, (6, 0))
        add(hint(a, t("Cosa fa la luce quando la sua zona è nera: tiene l'ultimo colore all'intensità minima, "
                    "va su un bianco tenue o si spegne."), wrap=520))
        add(Slider(a, t("Saturazione luce"), 0.5, 2.0, dev.saturation, lambda v: self._set("saturation", float(v)),
                   15, "{:.1f}", VIOLET, help_text=t("Colori più vivi (>1) o più tenui (<1) solo per questa luce.")))
        top_rate = core.MAX_RATE.get(dev.kind, 30)
        add(Slider(a, t("Aggiornamenti/sec"), 1, top_rate, min(dev.max_rate, top_rate),
                   lambda v: self._set("max_rate", float(v)), None, color=MUTED,
                   help_text=t("Già impostato bene dai profili: di solito non serve toccarlo.")))
        add(neon_switch(a, t("Luminosità segue schermo/musica"), dev.dynamic_brightness,
                        lambda v: self._set("dynamic_brightness", v)))
        ctk.CTkLabel(a, text=t("BILANCIAMENTO COLORE"), text_color=MUTED, font=font(10, "bold", mono=True),
                     anchor="w").grid(row=r, column=0, sticky="w", padx=12, pady=(10, 0))
        r += 1
        for key, lbl, col in (("wb_r", t("Rosso"), "#ff3b3b"), ("wb_g", t("Verde"), "#39ff88"),
                              ("wb_b", t("Blu"), "#3b8bff")):
            add(Slider(a, lbl, 40, 100, getattr(dev, key), lambda v, k=key: self._set(k, int(v)), 60, color=col))
        add(hint(a, t("Ogni marca di LED ha la sua tinta. Apri «Test colori» (scheda Schermo): se il bianco della "
                      "luce tira al blu abbassa il Blu, se tira al verde abbassa il Verde, finché assomiglia allo "
                      "schermo."), 10, wrap=540))

        if dev.kind == "wiz":
            box = ctk.CTkFrame(a, fg_color="transparent")
            ctk.CTkLabel(box, text=t("Luce centrale"), width=160, anchor="w", text_color=TEXT, font=font(12)).pack(side="left")
            cm = labeled_option(box, CENTER_MODES, dev.center_mode, lambda v: self._set("center_mode", v), 160)
            cm.pack(side="left", padx=8)
            ghost_button(box, t("Prova"), self._test_center, 70, 28, CYAN).pack(side="left")
            add(box, (6, 2))
            add(Slider(a, t("Intensità centrale"), 0, 100, dev.center_level, lambda v: self._set("center_level", int(v)),
                       100, color=YELLOW))
            add(neon_switch(a, t("Bianco per colori chiari (colori più tenui)"), dev.pastel_white,
                            lambda v: self._set("pastel_white", v), YELLOW))

        if dev.kind == "goveeble":
            gb = ctk.CTkFrame(a, fg_color="transparent")
            ctk.CTkLabel(gb, text=t("Comando colore"), width=160, anchor="w", text_color=TEXT,
                         font=font(12)).pack(side="left")
            opts = {t("Automatico"): "", "A": "02", "B": "0d", "C": "1501"}
            sel = ctk.CTkSegmentedButton(gb, values=list(opts),
                                         command=lambda v: self._set("ble_color", opts[v], restart=True),
                                         selected_color=dim(CYAN, 0.45), selected_hover_color=dim(CYAN, 0.6),
                                         unselected_color=PANEL, unselected_hover_color=CARD_HI, fg_color=PANEL,
                                         text_color=TEXT, font=font(12))
            sel.set(next((k for k, v in opts.items() if v == (dev.ble_color or "")), t("Automatico")))
            sel.pack(side="left", padx=8)
            ghost_button(gb, t("Prova"), self._test, 70, 28, CYAN).pack(side="left")
            add(gb, (6, 2))
            add(hint(a, t("Ogni famiglia di luci Govee capisce un comando colore diverso. Se la luce si accende ma "
                          "non cambia colore, prova A, B e C premendo «Prova» ogni volta: tieni quello con cui "
                          "lampeggia rosso → verde → blu."), wrap=520))

        if dev.kind in SEGMENT_KINDS:
            add(neon_switch(a, t("Colori diversi lungo la luce"), dev.segment_mode,
                            lambda v: self._set("segment_mode", v, restart=True), MAGENTA), (6, 2))
            seg = ctk.CTkFrame(a, fg_color="transparent")
            ctk.CTkLabel(seg, text=t("Zone · direzione"), width=160, anchor="w", text_color=TEXT, font=font(12)).pack(side="left")
            self.nseg = ctk.CTkEntry(seg, width=46, height=28, fg_color=CARD, border_color=LINE, text_color=TEXT)
            self.nseg.insert(0, str(dev.segments))
            self.nseg.bind("<FocusOut>", self._set_segments)
            self.nseg.bind("<Return>", self._set_segments)
            self.nseg.pack(side="left", padx=(8, 6))
            lay = labeled_option(seg, LAYOUTS, dev.segment_layout, lambda v: self._set("segment_layout", v), 120,
                                 MAGENTA)
            lay.pack(side="left", padx=6)
            neon_switch(seg, t("Inverti"), dev.reverse, lambda v: self._set("reverse", v), MAGENTA).pack(side="left", padx=6)
            add(seg)
            add(hint(a, t("Divide lo schermo in N parti: verticale = dall'alto in basso, orizzontale = da sinistra a "
                        "destra. «Inverti» ribalta l'ordine se il colore scorre al contrario."), 10, wrap=540))

        bottom = ctk.CTkFrame(a, fg_color="transparent")
        ctk.CTkButton(bottom, text=t("Rimuovi luce"), width=110, height=26, corner_radius=6, fg_color="transparent",
                      border_width=1, border_color=dim(MAGENTA, 0.6), hover_color=dim(MAGENTA, 0.25),
                      text_color=MAGENTA, font=font(11), command=lambda: self.app.remove_device(self.dev)
                      ).pack(side="right")
        add(bottom, (8, 10))

    def toggle_adv(self):
        self.adv_open = not self.adv_open
        if self.adv_open:
            self.adv.grid(row=2, column=0, sticky="ew", padx=12, pady=(0, 12))
            self.adv_btn.configure(text=t("Avanzate  ▴"), text_color=CYAN, border_color=CYAN)
        else:
            self.adv.grid_remove()
            self.adv_btn.configure(text=t("Avanzate  ▾"), text_color=MUTED, border_color=LINE)

    def _set(self, key, value, restart=False):
        setattr(self.dev, key, value)
        self.app.schedule_save()
        if restart and self.app.engine.running:
            self.app.restart_engine()

    def _set_segments(self, _=None):
        try:
            n = max(1, min(64, int(self.nseg.get())))
        except ValueError:
            n = self.dev.segments
        self.nseg.delete(0, "end")
        self.nseg.insert(0, str(n))
        self._set("segments", n)

    def _test(self):
        name = self.dev.name or self.dev.ip
        if self.app.engine.running:
            self.app.stop_engine()
        self.app.set_status(t("Test «{name}»: rosso → verde → blu → bianco…", name=name))

        def run():
            try:
                info = core.test_device(self.dev)
                msg = t("Test «{name}» inviato.", name=name) + (f" {info}" if info else "")
            except Exception as e:  # noqa: BLE001
                msg = t("Test «{name}» non riuscito: {e}", name=name, e=e)
            self.app.after(0, lambda: self.app.set_status(msg))
        threading.Thread(target=run, daemon=True).start()

    def _test_center(self):
        if self.app.engine.running:
            self.app.stop_engine()
        report = lambda msg: self.app.after(0, lambda: self.app.set_status(msg))  # noqa: E731
        threading.Thread(target=core.test_center, args=(self.dev, report), daemon=True).start()

    def update_preview(self, source, light, bri):
        self.sw_screen.configure(fg_color=hexcolor(source))
        k = 0.35 + 0.65 * max(0.0, min(1.0, bri / 100.0))
        c = hexcolor([v * k for v in light])
        self.sw_light.configure(fg_color=c, border_color=hexcolor(light))


# ============================================================================ scheda compatta (griglia)

class MiniCard(ctk.CTkFrame):
    """Scheda compatta nella griglia: anteprima colore, nome, on/off. Un clic apre il menu completo."""

    def __init__(self, master, app: "App", dev: DeviceConfig):
        super().__init__(master, corner_radius=14, fg_color=CARD, border_width=1, border_color=LINE,
                         height=132)
        self.app, self.dev = app, dev
        self.grid_propagate(False)
        self.columnconfigure(1, weight=1)
        left = ctk.CTkFrame(self, fg_color="transparent")
        left.grid(row=0, column=0, rowspan=2, padx=(14, 10), pady=(16, 0), sticky="n")
        self.ic = ctk.CTkLabel(left, text="", image=icon_img(core.default_icon(dev), CYAN if dev.enabled else MUTED, 40))
        self.ic.pack(side="left")
        self.orb = ctk.CTkFrame(left, width=16, height=16, corner_radius=8, fg_color=LINE,
                                border_width=1, border_color=LINE)
        self.orb.pack(side="left", padx=(8, 0), anchor="s", pady=(0, 2))
        name = dev.name or dev.ip
        self.title = ctk.CTkLabel(self, text=name if len(name) <= 22 else name[:21] + "…", anchor="w",
                                  text_color=TEXT, font=font(13, "bold"))
        self.title.grid(row=0, column=1, sticky="sw", pady=(18, 0), padx=(0, 10))
        kind = kind_short(dev.kind)
        self.kind = ctk.CTkLabel(self, text=kind.upper(), anchor="w", text_color=MUTED, font=font(9, mono=True))
        self.kind.grid(row=1, column=1, sticky="nw", padx=(0, 10))
        bottom = ctk.CTkFrame(self, fg_color="transparent")
        bottom.grid(row=2, column=0, columnspan=2, sticky="ew", padx=14, pady=(12, 12))
        bottom.columnconfigure(1, weight=1)
        self.power = PowerToggle(bottom, dev.enabled, self._toggle)
        self.power.grid(row=0, column=0, sticky="w")
        self.val = ctk.CTkLabel(bottom, text=f"{dev.intensity}%", text_color=CYAN, font=font(12, "bold", mono=True))
        self.val.grid(row=0, column=1, sticky="w", padx=(4, 0))
        ctk.CTkButton(bottom, text="⋯", width=34, height=28, corner_radius=14, border_spacing=0, fg_color=PANEL,
                      hover_color=CARD_HI,
                      text_color=MUTED, font=font(15, "bold"), command=self.open).grid(row=0, column=2, sticky="e")
        # barra luminosa: il colore che la luce sta mostrando adesso
        self.glow = ctk.CTkFrame(self, height=4, corner_radius=2, fg_color=LINE)
        self.glow.place(relx=0.5, rely=1.0, y=-5, relwidth=0.84, anchor="s")
        for w in (self, self.orb, self.ic, left, self.title, self.kind):
            w.bind("<Button-1>", lambda e: self.open())
            w.bind("<Enter>", lambda e: self.configure(border_color=dim(CYAN, 0.7)))
            w.bind("<Leave>", lambda e: self.configure(border_color=LINE))
        self.refresh()

    def _toggle(self, v):
        self.app.set_device_enabled(self.dev, v)

    def refresh(self):
        on = self.dev.enabled
        self.power.set(on)
        self.val.configure(text=f"{self.dev.intensity}%" if on else t("spenta"), text_color=CYAN if on else MUTED)
        self.ic.configure(image=icon_img(core.default_icon(self.dev), CYAN if on else MUTED, 40))
        self.title.configure(text_color=TEXT if on else MUTED)
        if not on:
            self.clear_preview()

    def clear_preview(self):
        self.orb.configure(fg_color=LINE, border_color=LINE)
        self.glow.configure(fg_color=LINE)

    def open(self):
        DetailDialog(self.app, self.dev)

    def update_preview(self, source, light, bri):
        if not self.dev.enabled:
            return
        k = 0.35 + 0.65 * max(0.0, min(1.0, bri / 100.0))
        c = hexcolor([v * k for v in light])
        self.orb.configure(fg_color=c, border_color=hexcolor(light))
        self.glow.configure(fg_color=c)


# ============================================================================ mappa della stanza

class RoomMap(ctk.CTkFrame):
    """Vista frontale della scrivania: lo schermo al centro e le luci attorno, da trascinare dove sono
    davvero. La posizione sceglie da sola la zona dello schermo da cui la luce prende il colore."""

    SCREEN = (0.34, 0.26, 0.66, 0.66)          # x0, y0, x1, y1 (frazioni dell'area)
    WHOLE = (0.015, 0.03, 0.235, 0.5)           # riquadro "tutto lo schermo"
    BAND = 0.075                                 # spessore della fascia "bordo" (frazione della larghezza)
    HOME = {"intero": (0.125, 0.15), "centro": (0.5, 0.46), "sinistra": (0.15, 0.62), "destra": (0.86, 0.46),
            "alto": (0.5, 0.06), "basso": (0.5, 0.84), "bordo sinistro": (0.30, 0.46),
            "bordo destro": (0.70, 0.46), "bordo alto": (0.5, 0.165), "bordo basso": (0.5, 0.71)}

    def __init__(self, master, app):
        super().__init__(master, fg_color="transparent")
        self.app = app
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)
        hint(self, t("Trascina ogni luce dove si trova rispetto al monitor: prende il colore da quella parte "
                     "dello schermo. Vicino al bordo usa solo la fascia esterna; nel riquadro in alto a sinistra "
                     "segue tutto lo schermo. Clic su una luce per aprirne le impostazioni."), 11, 760).grid(
            row=0, column=0, sticky="w", padx=6, pady=(0, 6))
        import tkinter as tk
        self.cv = tk.Canvas(self, bg=BG, highlightthickness=1, highlightbackground=LINE, bd=0)
        self.cv.grid(row=1, column=0, sticky="nsew")
        self.cv.bind("<Configure>", lambda e: self.redraw())
        self.items = {}            # id(dev) -> (cerchio, etichetta, dev)
        self._drag = None
        self.cv.tag_bind("light", "<ButtonPress-1>", self._press)
        self.cv.tag_bind("light", "<B1-Motion>", self._move)
        self.cv.tag_bind("light", "<ButtonRelease-1>", self._release)

    # geometria
    def _wh(self):
        return max(200, self.cv.winfo_width()), max(160, self.cv.winfo_height())

    def zone_at(self, fx, fy):
        w, h = self._wh()
        x0, y0, x1, y1 = self.SCREEN
        wx0, wy0, wx1, wy1 = self.WHOLE
        if wx0 <= fx <= wx1 and wy0 <= fy <= wy1:
            return "intero"
        if x0 <= fx <= x1 and y0 <= fy <= y1:
            return "centro"
        dx = max(x0 - fx, 0, fx - x1) * w            # distanza dallo schermo in pixel
        dy = max(y0 - fy, 0, fy - y1) * h
        band = self.BAND * w
        if max(dx, dy) <= band:
            if dx >= dy:
                return "bordo sinistro" if fx < x0 else "bordo destro"
            return "bordo alto" if fy < y0 else "bordo basso"
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        ax, ay = (fx - cx) / ((x1 - x0) / 2), (fy - cy) / ((y1 - y0) / 2)
        if abs(ax) >= abs(ay):
            return "sinistra" if ax < 0 else "destra"
        return "alto" if ay < 0 else "basso"

    def _pos(self, d, i_in_zone):
        if 0 <= d.map_x <= 1 and 0 <= d.map_y <= 1:
            return d.map_x, d.map_y
        fx, fy = self.HOME.get(d.zone, self.HOME["intero"])
        if d.zone == "intero":          # in colonna dentro il riquadro, poi una seconda colonna
            col, r = divmod(i_in_zone, 3)
            return min(0.2, fx - (0.05 if i_in_zone >= 3 else 0) + col * 0.1), fy + r * 0.125
        off = ((i_in_zone + 1) // 2) * (1 if i_in_zone % 2 else -1)
        if d.zone in ("alto", "basso", "bordo alto", "bordo basso", "centro"):
            return min(0.97, max(0.03, fx + off * 0.07)), fy
        return fx, min(0.95, max(0.05, fy + off * 0.11))

    # disegno
    def redraw(self):
        cv = self.cv
        cv.delete("all")
        self.items = {}
        w, h = self._wh()
        x0, y0, x1, y1 = self.SCREEN
        band = self.BAND * w
        # fascia "bordo"
        cv.create_rectangle(x0 * w - band, y0 * h - band, x1 * w + band, y1 * h + band, outline=dim(CYAN, 0.35),
                            dash=(4, 4))
        # schermo
        cv.create_rectangle(x0 * w, y0 * h, x1 * w, y1 * h, fill=PANEL, outline=CYAN, width=2)
        cv.create_text((x0 + x1) / 2 * w, (y0 + y1) / 2 * h, text=t("SCHERMO"), fill=dim(CYAN, 0.5),
                       font=(_MONO, 13, "bold"))
        # piede e scrivania
        cx = (x0 + x1) / 2 * w
        cv.create_rectangle(cx - 10, y1 * h, cx + 10, y1 * h + band * 0.9, fill=LINE, outline="")
        cv.create_line(0.04 * w, 0.95 * h, 0.96 * w, 0.95 * h, fill=LINE, width=3)
        # etichette delle zone esterne
        for z, (fx, fy) in (("sinistra", (0.07, 0.9)), ("destra", (0.93, 0.9)), ("alto", (0.72, 0.035)),
                            ("basso", (0.72, 0.92))):
            cv.create_text(fx * w, fy * h, text=t(z).upper(), fill=dim(MUTED, 0.6), font=(_MONO, 9))
        wx0, wy0, wx1, wy1 = self.WHOLE
        cv.create_rectangle(wx0 * w, wy0 * h, wx1 * w, wy1 * h, outline=dim(MAGENTA, 0.6), dash=(3, 3))
        cv.create_text((wx0 + wx1) / 2 * w, wy0 * h + 10, text=t("TUTTO LO SCHERMO"), fill=dim(MAGENTA, 0.8),
                       font=(_MONO, 8, "bold"))
        # luci
        seen = {}
        for d in self.app.cfg.devices:
            i = seen.get(d.zone, 0)
            seen[d.zone] = i + 1
            fx, fy = self._pos(d, i)
            self._draw_light(d, fx * w, fy * h)

    def _draw_light(self, d, x, y):
        cv, r = self.cv, 13
        on = d.enabled
        tag = f"d{id(d)}"
        dot = cv.create_oval(x - r, y - r, x + r, y + r, fill=CARD if on else BG,
                             outline=CYAN if on else LINE, width=2, tags=("light", tag))
        name = d.name or d.ip
        name = name if len(name) <= 18 else name[:17] + "…"
        lbl = cv.create_text(x, y + r + 9, text=name, fill=TEXT if on else MUTED, font=(_FONT, 9, "bold"),
                             tags=("light", tag))
        zl = cv.create_text(x, y + r + 21, text=t(d.zone), fill=dim(CYAN, 0.6) if on else LINE,
                            font=(_MONO, 8), tags=("light", tag))
        self.items[id(d)] = (dot, lbl, zl, d)

    def update_live(self, preview):
        for key, (dot, _l, _z, d) in self.items.items():
            p = preview.get(key) if d.enabled else None
            try:
                if p:
                    _src, light, bri = p
                    k = 0.35 + 0.65 * max(0.0, min(1.0, bri / 100.0))
                    self.cv.itemconfigure(dot, fill=hexcolor([v * k for v in light]), outline=hexcolor(light))
                elif d.enabled:
                    self.cv.itemconfigure(dot, fill=CARD, outline=CYAN)
            except Exception:  # noqa: BLE001
                pass

    # trascinamento
    def _find(self, event):
        cur = self.cv.find_withtag("current")
        for key, (dot, lbl, zl, d) in self.items.items():
            if cur and cur[0] in (dot, lbl, zl):
                return key, d
        return None, None

    def _press(self, event):
        key, d = self._find(event)
        if d is not None:
            self._drag = (key, d, event.x, event.y, event.x, event.y)

    def _move(self, event):
        if not self._drag:
            return
        key, d, sx, sy, lx, ly = self._drag
        w, h = self._wh()
        x = min(max(event.x, 14), w - 14)
        y = min(max(event.y, 14), h - 34)
        for it in self.items[key][:3]:
            self.cv.move(it, x - lx, y - ly)
        z = self.zone_at(x / w, y / h)
        self.cv.itemconfigure(self.items[key][2], text=t(z), fill=AMBER)
        self._drag = (key, d, sx, sy, x, y)

    def _release(self, event):
        if not self._drag:
            return
        key, d, sx, sy, x, y = self._drag
        self._drag = None
        if abs(x - sx) + abs(y - sy) < 5:          # clic senza spostare: apre le impostazioni
            DetailDialog(self.app, d)
            return
        w, h = self._wh()
        d.map_x, d.map_y = round(x / w, 4), round(y / h, 4)
        old, d.zone = d.zone, self.zone_at(x / w, y / h)
        self.app.schedule_save()
        self.redraw()
        if old != d.zone:
            self.app.notify(t("{name}: ora segue la zona «{zone}».", name=d.name or d.ip, zone=t(d.zone)))


# ============================================================================ finestre secondarie

class Dialog(ctk.CTkToplevel):
    def __init__(self, app, title, size="560x520"):
        super().__init__(app)
        self.app = app
        self.title(title)
        self.geometry(size)
        self.configure(fg_color=BG)
        self.transient(app)
        self.after(200, self.lift)
        self.after(250, lambda: sysint.apply_icon(self, core.resource_path))   # CTk rimette la sua icona a 200 ms


class AddDialog(Dialog):
    """Aggiungi una luce: scegli il tipo, poi IP o collegamento guidato."""

    def __init__(self, app):
        super().__init__(app, t("Aggiungi luce"), "520x300")
        self.columnconfigure(0, weight=1)
        ctk.CTkLabel(self, text=t("AGGIUNGI LUCE"), text_color=CYAN, font=font(16, "bold", mono=True)).grid(
            row=0, column=0, sticky="w", padx=18, pady=(16, 4))
        hint(self, t("Scegli il tipo. Le luci in rete (WiZ, Govee, WLED, LIFX, Yeelight) vogliono l'IP; hub e "
                   "periferiche del PC si collegano con una procedura guidata."), wrap=470).grid(row=1, column=0, sticky="w",
                                                                                      padx=18)
        self.to_kind = {kind_label(k): k for k in brands.available_kinds()}
        self.kind = option(self, list(self.to_kind), self._changed, 360)
        self.kind.grid(row=2, column=0, sticky="w", padx=18, pady=(14, 6))
        self.ip = ctk.CTkEntry(self, placeholder_text=t("IP es. 192.168.1.50"), width=360, height=32,
                               fg_color=PANEL, border_color=LINE, text_color=TEXT)
        self.ip.grid(row=3, column=0, sticky="w", padx=18, pady=6)
        self.msg = hint(self, "")
        self.msg.grid(row=4, column=0, sticky="w", padx=18)
        neon_button(self, t("AGGIUNGI"), self.add, CYAN, 140, 36, filled=True).grid(row=5, column=0, sticky="e",
                                                                                padx=18, pady=16)
        self._changed(self.kind.get())

    def _changed(self, label):
        kind = self.to_kind[label]
        hub = kind in brands.HUB_KINDS
        self.ip.configure(state="normal")
        if hub:
            self.ip.delete(0, "end")
            self.ip.configure(state="disabled", placeholder_text=t("si collega nel passo successivo"))
        else:
            self.ip.configure(placeholder_text=t("IP es. 192.168.1.50"))

    def add(self):
        kind = self.to_kind[self.kind.get()]
        if kind in brands.HUB_KINDS:
            self.destroy()
            PairDialog(self.app, brands.KIND_ALIASES.get(kind, kind), flavor=kind)
            return
        ip = self.ip.get().strip()
        if not ip:
            self.msg.configure(text=t("Scrivi l'IP della luce (lo trovi nell'app del produttore)."), text_color=MAGENTA)
            return
        if self.app.add_device(DeviceConfig(kind=kind, ip=ip, name=f"{kind_label(kind)} {ip}")):
            self.app.devices_changed()
        self.destroy()


PAIR_HELP = {
    "hue": "Inserisci l'IP del Bridge Hue (app Hue → Impostazioni → Bridge Hue → ⓘ).\n"
           "Premi «Collega», poi entro 30 secondi premi il pulsante rotondo al centro del Bridge.",
    "dirigera": "Inserisci l'IP dell'hub IKEA DIRIGERA.\n"
                "Premi «Collega», poi entro 60 secondi premi il pulsante d'azione sotto all'hub.",
    "nanoleaf": "Inserisci l'IP del Nanoleaf. Tieni premuto il tasto di accensione 5–7 secondi (i LED "
                "lampeggiano), poi premi subito «Collega».",
    "ha": "Indirizzo di Home Assistant (es. http://homeassistant.local:8123) e un token "
          "(profilo → Sicurezza → Token di accesso a lungo termine). Così usi qualsiasi luce di Home Assistant.",
    "asus": "Scheda madre, scheda video e ARGB tramite il kit ASUS Aura di Armoury Crate. "
            "Se Armoury Crate non condivide le luci, usa «PC · OpenRGB».",
    "razer": "Periferiche Razer tramite Razer Chroma: serve Synapse aperto con «Chroma Apps» attivo.",
    "logitech": "Periferiche Logitech G: serve G HUB aperto.",
    "corsair": "RAM e periferiche Corsair: serve iCUE aperto con «Abilita SDK» attivo. Usa una sola strada "
               "per la RAM (iCUE oppure Armoury Crate).",
    "openrgb": "OpenRGB aperto (una sola volta) con il server SDK avviato. Scegli il dispositivo intero oppure "
               "le singole zone (es. le prese ARGB della scheda madre): non entrambi.",
    "lotus": "Strisce LED Bluetooth comandate dalle app Lotus Lantern, LotusLamp X o duoCo Strip (nome Bluetooth "
             "ELK-BLEDOM, MELK, LEDBLE…). Serve il Bluetooth del computer acceso e la striscia vicina. Prima di "
             "premere «Collega» chiudi del tutto l'app sul telefono: la striscia accetta una sola connessione alla "
             "volta.",
    "goveeble": "Lampadine e strisce Govee via Bluetooth: per i modelli che nell'app Govee Home non hanno "
                "«LAN Control». Serve il Bluetooth del computer acceso e la luce entro pochi metri. Prima di premere "
                "«Collega» chiudi l'app Govee sul telefono: la luce accetta una sola connessione Bluetooth alla volta "
                "(dal telefono resta comandabile via Wi-Fi). Se hai «LAN Control», usa invece «Govee»: è più veloce.",
    "bequiet": "be quiet! non ha un suo programma per le luci: cooler (Dark Rock, Pure Loop, Silent Loop…) e "
               "ventole Light Wings si collegano a una presa ARGB a 3 pin della scheda madre o a un hub ARGB, e si "
               "comandano tramite OpenRGB. Apri OpenRGB con il server SDK avviato, premi «Collega» e scegli la "
               "presa a cui è collegato il cooler (es. «Aura Addressable 3»). Se la presa risulta con 0 LED, in "
               "OpenRGB selezionala → Resize e inserisci il numero di LED.",
}


class PairDialog(Dialog):
    def __init__(self, app: "App", kind: str, ip: str = "", flavor: str = ""):
        flavor = flavor or kind
        super().__init__(app, t("Collega {kind}", kind=kind_label(flavor)), "600x620")
        self.kind = kind
        self.flavor = flavor
        self.columnconfigure(0, weight=1)
        self.rowconfigure(5, weight=1)
        self.token = ""
        self.found = []
        self.checks = []
        ctk.CTkLabel(self, text=kind_label(flavor).upper(), text_color=CYAN,
                     font=font(15, "bold", mono=True)).grid(row=0, column=0, sticky="w", padx=18, pady=(16, 4))
        hint(self, t(PAIR_HELP[flavor]), wrap=550).grid(row=1, column=0, sticky="ew", padx=18)
        form = ctk.CTkFrame(self, fg_color="transparent")
        form.grid(row=2, column=0, sticky="ew", padx=18, pady=(10, 0))
        form.columnconfigure(1, weight=1)
        self.addr = self.tok = None
        if kind == "ha":
            ctk.CTkLabel(form, text=t("Indirizzo"), text_color=TEXT).grid(row=0, column=0, sticky="w")
            self.addr = ctk.CTkEntry(form, placeholder_text="http://homeassistant.local:8123", fg_color=PANEL,
                                     border_color=LINE)
            self.addr.grid(row=0, column=1, sticky="ew", padx=8, pady=3)
            ctk.CTkLabel(form, text="Token", text_color=TEXT).grid(row=1, column=0, sticky="w")
            self.tok = ctk.CTkEntry(form, show="•", fg_color=PANEL, border_color=LINE)
            self.tok.grid(row=1, column=1, sticky="ew", padx=8, pady=3)
        elif kind not in brands.PC_KINDS and kind not in brands.BLE_KINDS:
            ctk.CTkLabel(form, text="IP", text_color=TEXT).grid(row=0, column=0, sticky="w")
            self.addr = ctk.CTkEntry(form, placeholder_text="127.0.0.1" if kind == "openrgb" else "192.168.1.x",
                                     fg_color=PANEL, border_color=LINE)
            self.addr.grid(row=0, column=1, sticky="ew", padx=8, pady=3)
            default = ip or ("127.0.0.1" if kind == "openrgb" else "")
            if default:
                self.addr.insert(0, default)
        self.go = neon_button(self, t("COLLEGA"), self.connect, CYAN, 140, 34)
        self.go.grid(row=3, column=0, pady=10)
        self.msg = ctk.CTkLabel(self, text="", wraplength=540, justify="left", text_color=TEXT, font=font(12))
        self.msg.grid(row=4, column=0, sticky="w", padx=18)
        self.list = ctk.CTkScrollableFrame(self, fg_color=PANEL, corner_radius=8)
        self.list.grid(row=5, column=0, sticky="nsew", padx=18, pady=6)
        self.add_btn = neon_button(self, t("AGGIUNGI SELEZIONATE"), self.add, GREEN, 210, 36, filled=True,
                                   state="disabled")
        self.add_btn.grid(row=6, column=0, pady=(4, 16))

    def say(self, text):
        self.after(0, lambda: self.msg.configure(text=text))

    def connect(self):
        self.go.configure(state="disabled")
        addr = self.addr.get().strip() if self.addr is not None else "local"
        tok = self.tok.get().strip() if self.tok is not None else ""
        threading.Thread(target=self._connect, args=(addr, tok), daemon=True).start()

    def _wait(self, fn, seconds, text):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            self.say(f"{text}  ({int(end - time.monotonic())} s)")
            try:
                res = fn()
            except Exception:  # noqa: BLE001
                res = None
            if res:
                return res
            time.sleep(2)
        return None

    def _connect(self, addr, tok):
        k = self.kind
        try:
            if not addr:
                raise ValueError(t("inserisci l'indirizzo"))
            token = tok or self.app.known_token(k, addr)
            if not token and k == "hue":
                token = self._wait(lambda: brands.hue_pair(addr), 35, t("Premi ora il pulsante sul Bridge Hue…"))
            elif not token and k == "nanoleaf":
                token = self._wait(lambda: brands.nanoleaf_pair(addr), 35, t("In attesa del Nanoleaf…"))
            elif not token and k == "dirigera":
                code, ver = brands.dirigera_start_pair(addr)
                token = self._wait(lambda: brands.dirigera_finish_pair(addr, code, ver), 60,
                                   t("Premi ora il pulsante d'azione sotto l'hub DIRIGERA…"))
            if k in brands.BLE_KINDS:
                self.say(t("Cerco strisce Bluetooth vicine (circa 6 secondi)…") if k == "lotus" else
                         t("Cerco luci Govee Bluetooth vicine (circa 6 secondi)…"))
            if k != "openrgb" and k not in brands.PC_KINDS and k not in brands.BLE_KINDS and not token:
                raise ValueError(t("abbinamento non riuscito (pulsante non premuto in tempo?)"))
            self.token = token or ""
            lights = brands.list_hub_lights(k, addr, self.token, addr if k == "ha" else "")
        except Exception as e:  # noqa: BLE001
            self.say(t("Errore: {e}", e=e))
            self.after(0, lambda: self.go.configure(state="normal"))
            return
        self.found = [(addr, l) for l in lights]
        self.after(0, self._show)

    def _show(self):
        for w in self.list.winfo_children():
            w.destroy()
        self.checks = []
        for _, l in self.found:
            label = l["name"] + ("" if l.get("color", True) or self.kind == "openrgb" else t("  (solo bianco)"))
            cb = ctk.CTkCheckBox(self.list, text=label, text_color=TEXT, font=font(12), fg_color=CYAN,
                                 hover_color=dim(CYAN, 0.5), border_color=LINE, checkmark_color=BG)
            if self.flavor == "bequiet":
                # preseleziona solo le prese ARGB della scheda madre, dove si collegano i LED be quiet!
                if any(w in l["name"].lower() for w in ("addressable", "argb", "header", "jrainbow", "led strip")):
                    cb.select()
            elif l.get("color", True):
                cb.select()
            cb.pack(anchor="w", pady=3, padx=6)
            self.checks.append(cb)
        self.msg.configure(text=t("Collegato. Trovate {n} luci: scegli quali usare.", n=len(self.found)) if self.found
                           else t("Collegato, ma non ho trovato luci."))
        self.add_btn.configure(state="normal" if self.found else "disabled")

    def add(self):
        n = 0
        for cb, (addr, l) in zip(self.checks, self.found):
            if not cb.get():
                continue
            name = l["name"].strip(" └")
            d = DeviceConfig(kind=self.kind, ip="" if self.kind == "ha" else addr,
                             name=f"be quiet! · {name}" if self.flavor == "bequiet" else name,
                             token=self.token, light_id=str(l["light_id"]), url=addr if self.kind == "ha" else "",
                             icon="ventola" if self.flavor == "bequiet" else "")
            n += self.app.add_device(d)
        self.app.devices_changed()
        self.app.set_status(t("Aggiunte {n} luci.", n=n))
        self.destroy()


class DetailDialog(Dialog):
    """Menu completo di una luce (si apre cliccando la scheda compatta)."""

    def __init__(self, app, dev):
        if getattr(app, "detail", None) is not None:
            try:
                app.detail.destroy()
            except Exception:  # noqa: BLE001
                pass
        super().__init__(app, dev.name or dev.ip, "640x720")
        app.detail = self
        self.dev = dev
        body = ctk.CTkScrollableFrame(self, fg_color="transparent", scrollbar_button_color=LINE,
                                      scrollbar_button_hover_color=CYAN)
        body.pack(fill="both", expand=True, padx=10, pady=10)
        body.columnconfigure(0, weight=1)
        pick = ctk.CTkFrame(body, fg_color=CARD, corner_radius=10, border_width=1, border_color=LINE)
        pick.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        head = ctk.CTkFrame(pick, fg_color="transparent")
        head.pack(fill="x", padx=12, pady=(10, 4))
        ctk.CTkLabel(head, text=t("ICONA"), text_color=MUTED, font=font(11, "bold", mono=True)).pack(side="left")
        self.icon_name = ctk.CTkLabel(head, text="", text_color=CYAN, font=font(11, mono=True))
        self.icon_name.pack(side="left", padx=10)
        grid = ctk.CTkFrame(pick, fg_color="transparent")
        grid.pack(padx=8, pady=(0, 10))
        self.icon_btns = {}
        for i, key in enumerate(core.ICONS):
            b = ctk.CTkButton(grid, text="", width=46, height=46, corner_radius=10, border_width=0, border_spacing=0,
                              hover_color=CARD_HI, command=lambda k=key: self.set_icon(k))
            b.grid(row=i // 6, column=i % 6, padx=4, pady=4)
            self.icon_btns[key] = b
        self.paint_icons()
        self.card = DeviceCard(body, app, dev)
        self.card.grid(row=1, column=0, sticky="ew")
        self.card.toggle_adv()
        self.protocol("WM_DELETE_WINDOW", self.close)

    def set_icon(self, key):
        self.dev.icon = key
        self.app.schedule_save()
        self.paint_icons()

    def paint_icons(self):
        cur = core.default_icon(self.dev)
        for key, b in self.icon_btns.items():
            sel = key == cur
            b.configure(image=icon_img(key, BG if sel else CYAN, 28), fg_color=CYAN if sel else PANEL,
                        hover_color=dim(CYAN, 0.8) if sel else CARD_HI)
        self.icon_name.configure(text=t(core.ICONS.get(cur, "")))

    def close(self):
        self.app.detail = None
        self.destroy()
        self.app.rebuild_cards()


class DiagDialog(Dialog):
    def __init__(self, app):
        super().__init__(app, t("Diagnostica periferiche PC"), "680x540")
        box = ctk.CTkTextbox(self, font=font(12, mono=True), fg_color=PANEL, text_color=GREEN, border_width=1,
                             border_color=LINE)
        box.pack(fill="both", expand=True, padx=14, pady=(14, 6))
        box.insert("end", t("> controllo in corso…\n"))

        def copy():
            app.clipboard_clear()
            app.clipboard_append(box.get("1.0", "end"))
            app.set_status(t("Diagnostica copiata negli appunti."))
        neon_button(self, t("COPIA TESTO"), copy, CYAN, 140, 32).pack(pady=(0, 14))

        ble = [d.light_id or d.ip for d in app.cfg.devices if d.kind == "lotus"]
        gble = [d.light_id or d.ip for d in app.cfg.devices if d.kind == "goveeble"]
        if (ble or gble) and app.engine.running:
            app.stop_engine()          # il Bluetooth accetta una sola connessione: la prova ha bisogno della striscia

        def run():
            import pcsdk
            try:
                txt = pcsdk.diagnostics()
            except Exception as e:  # noqa: BLE001
                txt = t("Errore diagnostica: {e}", e=e)
            show(txt + ("\n\n" + t("> prova Bluetooth in corso (circa 30 secondi)…") if ble or gble else ""))
            if ble or gble:
                try:
                    txt += "\n" + pcsdk.diagnostics_ble(ble, gble)
                except Exception as e:  # noqa: BLE001
                    txt += "\n" + t("Errore diagnostica: {e}", e=e)
                show(txt)

        def show(txt):
            app.after(0, lambda: (box.delete("1.0", "end"), box.insert("end", txt)))
        threading.Thread(target=run, daemon=True).start()


class ColorTest(ctk.CTkToplevel):
    COLORS = [("Rosso", (255, 0, 0)), ("Arancione", (255, 110, 0)), ("Giallo", (255, 220, 0)),
              ("Verde", (0, 255, 0)), ("Ciano", (0, 230, 255)), ("Blu", (0, 40, 255)),
              ("Viola", (140, 0, 255)), ("Magenta", (255, 0, 200)), ("Bianco", (255, 255, 255))]

    def __init__(self, app):
        super().__init__(app)
        self.app, self.i = app, 0
        x, y, w, h = 0, 0, self.winfo_screenwidth(), self.winfo_screenheight()
        try:
            import mss
            with mss.mss() as sct:
                mons = sct.monitors
                m = mons[app.cfg.monitor] if 0 < app.cfg.monitor < len(mons) else mons[1]
                x, y, w, h = m["left"], m["top"], m["width"], m["height"]
        except Exception:  # noqa: BLE001
            pass
        self.overrideredirect(True)
        self.geometry(f"{w}x{h}+{x}+{y}")
        self.after(250, lambda: sysint.apply_icon(self, core.resource_path))
        self.attributes("-topmost", True)
        self.lbl = ctk.CTkLabel(self, text="", font=font(22, "bold", mono=True))
        self.lbl.place(relx=0.5, rely=0.5, anchor="center")
        hint_ = ctk.CTkLabel(self, text=t("Clic o Esc per chiudere · spazio = colore successivo"),
                             font=font(12, mono=True), text_color="#000000", fg_color="transparent")
        hint_.place(relx=0.5, rely=0.56, anchor="center")
        self.hint_lbl = hint_
        for w_ in (self, self.lbl, hint_):
            w_.bind("<Button-1>", lambda e: self.close())
        self.bind("<Escape>", lambda e: self.close())
        self.bind("<space>", lambda e: self.next(manual=True))
        self.focus_force()
        if not app.engine.running and app.cfg.mode == "schermo":
            app.start_engine()
        self.job = None
        self.show()

    def show(self):
        name, rgb = self.COLORS[self.i]
        c = hexcolor(rgb)
        self.configure(fg_color=c)
        txt = "#000000" if sum(rgb) > 380 else "#ffffff"
        self.lbl.configure(text=t(name).upper(), fg_color=c, text_color=txt)
        self.hint_lbl.configure(fg_color=c, text_color=txt)
        self.job = self.after(3000, self.next)

    def next(self, manual=False):
        if self.job:
            self.after_cancel(self.job)
        self.i = (self.i + 1) % len(self.COLORS)
        self.show()

    def close(self):
        if self.job:
            self.after_cancel(self.job)
        self.destroy()


# ============================================================================ finestra principale

class App(ctk.CTk):
    def __init__(self, autostart=False, lock=None):
        self.lock = lock
        sysint.set_app_id()
        super().__init__()
        self.title(APP_NAME)
        sysint.apply_icon(self, core.resource_path)
        self.geometry("900x960")
        self.minsize(780, 680)
        self.configure(fg_color=BG)
        self.cfg = core.load_config()
        i18n.set_lang(self.cfg.lang)
        if self.cfg.profile not in core.profile_names(self.cfg):
            self.cfg.profile = core.DEFAULT_PROFILE
        self.engine = core.SyncEngine(self.cfg)
        self._save_job = None
        self.cards: list[DeviceCard] = []
        self.empty = None
        self.prof_btns = {}

        self.columnconfigure(0, weight=1)
        self.rowconfigure(4, weight=1)

        # --- intestazione
        head = ctk.CTkFrame(self, fg_color="transparent")
        head.grid(row=0, column=0, sticky="ew", padx=20, pady=(16, 6))
        head.columnconfigure(1, weight=1)
        title = ctk.CTkFrame(head, fg_color="transparent")
        title.grid(row=0, column=0, sticky="w")
        ctk.CTkLabel(title, text="OPEN", text_color=MAGENTA, font=font(26, "bold", mono=True)).pack(side="left")
        ctk.CTkLabel(title, text="AMBIENT", text_color=CYAN, font=font(26, "bold", mono=True)).pack(side="left")
        ctk.CTkLabel(title, text=f"  v{APP_VERSION}", text_color=MUTED, font=font(11, mono=True)).pack(
            side="left", pady=(10, 0))
        self.btn = neon_button(head, t("▶  AVVIA"), self.toggle, GREEN, 130, 40, filled=True)
        self.btn.grid(row=0, column=2)
        right = ctk.CTkFrame(head, fg_color="transparent")
        right.grid(row=0, column=1, sticky="e", padx=(0, 14))
        self.live = ctk.CTkLabel(right, text="", text_color=GREEN, font=font(12, "bold", mono=True))
        self.live.pack(side="right")
        # cosa fa START con il profilo attivo: sync schermo / sync musica / luce fissa
        self.mode_lbl = ctk.CTkLabel(right, text="", text_color=MUTED, font=font(11, "bold", mono=True))
        self.mode_lbl.pack(side="right", padx=(0, 14))
        self._live_blink = False
        self.status = ctk.CTkLabel(head, text=t("> pronto"), text_color=MUTED, font=font(11, mono=True),
                                   wraplength=760, justify="left", anchor="w")
        self.status.grid(row=1, column=0, columnspan=3, sticky="ew", pady=(6, 0))
        # avviso: programmi delle periferiche chiusi / luci non raggiungibili
        self.warn = ctk.CTkFrame(head, fg_color=dim(AMBER, 0.14), corner_radius=8, border_width=1,
                                 border_color=dim(AMBER, 0.7))
        self.warn.columnconfigure(0, weight=1)
        self.warn_lbl = ctk.CTkLabel(self.warn, text="", text_color=AMBER, font=font(12), justify="left",
                                     anchor="w", wraplength=520)
        self.warn_lbl.grid(row=0, column=0, sticky="ew", padx=(12, 6), pady=8)
        self.warn_btn = neon_button(self.warn, t("APRI OPENRGB"), self.open_openrgb, AMBER, 140, 30)
        self.warn_btn.grid(row=0, column=1, padx=(0, 10), pady=8)
        # avviso: nuova versione disponibile su GitHub (solo link alla pagina ufficiale, nessun download)
        self.upd = ctk.CTkFrame(head, fg_color=dim(CYAN, 0.12), corner_radius=8, border_width=1,
                                border_color=dim(CYAN, 0.7))
        self.upd.columnconfigure(0, weight=1)
        self.upd_lbl = ctk.CTkLabel(self.upd, text="", text_color=CYAN, font=font(12), justify="left", anchor="w",
                                    wraplength=480)
        self.upd_lbl.grid(row=0, column=0, sticky="ew", padx=(12, 6), pady=8)
        neon_button(self.upd, t("SCARICA"), self.open_update_page, CYAN, 110, 30).grid(row=0, column=1, pady=8)
        ghost_button(self.upd, t("Ignora"), self.skip_update, 80, 30).grid(row=0, column=2, padx=(6, 10), pady=8)
        self._upd_ver = None
        self._orgb_up = None          # ultimo stato noto del server OpenRGB
        self._orgb_launched = False

        # --- profili: un clic = impostazioni ideali + avvio
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.grid(row=1, column=0, pady=(10, 0))
        self.prof_labels = {}
        for i, (name, p) in enumerate(core.BUILTIN_PROFILES.items()):
            col = PROFILE_COLORS.get(name, CYAN)
            cell = ctk.CTkFrame(bar, fg_color="transparent")
            cell.grid(row=0, column=i, padx=16)
            b = CircleButton(cell, p["icon"], lambda n=name: self.activate_profile(n), col, 58, 22)
            b.pack()
            lbl = ctk.CTkLabel(cell, text=t(name).upper(), text_color=dim(col, 0.8), font=font(11, "bold", mono=True))
            lbl.pack(pady=(6, 0))
            self.prof_btns[name] = b
            self.prof_labels[name] = lbl
        self.prof_desc = hint(self, "")
        self.prof_desc.configure(anchor="center", justify="center")
        self.prof_desc.grid(row=2, column=0, pady=(8, 0))

        # --- schede
        self.tabs = ctk.CTkTabview(self, fg_color=PANEL, corner_radius=10, border_width=1, border_color=LINE,
                                   segmented_button_fg_color=BG, segmented_button_selected_color=dim(CYAN, 0.35),
                                   segmented_button_selected_hover_color=dim(CYAN, 0.5),
                                   segmented_button_unselected_color=BG,
                                   segmented_button_unselected_hover_color=CARD_HI, text_color=TEXT)
        self.tabs.grid(row=4, column=0, sticky="nsew", padx=16, pady=(8, 4))
        for name in ("Luci", "Mappa", "Schermo", "Lavoro e Relax", "Profili"):
            self.tabs.add(t(name))
        self.build_lights_tab()
        mtab = self.tabs.tab(t("Mappa"))
        mtab.columnconfigure(0, weight=1)
        mtab.rowconfigure(0, weight=1)
        self.room_map = RoomMap(mtab, self)
        self.room_map.grid(row=0, column=0, sticky="nsew", padx=6, pady=6)
        self.build_settings_tabs()

        # --- firma
        foot = ctk.CTkFrame(self, fg_color="transparent")
        foot.grid(row=5, column=0, sticky="ew", padx=20, pady=(2, 10))
        ctk.CTkLabel(foot, text="◢◤", text_color=MAGENTA, font=font(11, mono=True)).pack(side="left")
        ctk.CTkLabel(foot, text=t("  {app}  ·  un progetto di ", app=APP_NAME), text_color=MUTED,
                     font=font(11, mono=True)).pack(side="left")
        ctk.CTkLabel(foot, text=AUTHOR, text_color=CYAN, font=font(11, "bold", mono=True)).pack(side="left")
        ctk.CTkLabel(foot, text="◥◣", text_color=MAGENTA, font=font(11, mono=True)).pack(side="right")
        lang = ctk.CTkSegmentedButton(foot, values=["IT", "EN"], command=self.set_language, height=30, width=110,
                                      selected_color=dim(CYAN, 0.45), selected_hover_color=dim(CYAN, 0.6),
                                      unselected_color=PANEL, unselected_hover_color=CARD_HI, fg_color=PANEL,
                                      text_color=TEXT, font=font(14, "bold", mono=True))
        lang.set(i18n.LANG.upper())
        lang.pack(side="right", padx=12)

        self.toast = Toast(self)
        self.refresh_profiles()
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.after(150, self.tick)
        self.after(300, self.poll_commands)
        threading.Thread(target=self._auto_open_openrgb, daemon=True).start()
        self.after(1500, self.check_warnings)
        self.after(4000, self.check_update)
        # spegnimento / standby / blocco del PC → luci spente in dissolvenza
        self._ui_q = []                    # azioni da eseguire nel thread della finestra
        self._off_reasons = set()
        self._restore = None
        self._off_mutex = threading.Lock()
        self.sysev = sysint.SystemEvents(self._system_event, t("OpenAmbient sta spegnendo le luci…"))
        import tray
        self.tray = tray.Tray(self, core.resource_path("openambient.png"), list(core.BUILTIN_PROFILES))
        if sys.platform == "darwin":
            self.createcommand("::tk::mac::Quit", self._mac_quit)

    # ---------------------------------------------------------------- schede
    def build_lights_tab(self):
        tab = self.tabs.tab(t("Luci"))
        tab.columnconfigure(0, weight=1)
        tab.rowconfigure(1, weight=1)
        bar = ctk.CTkFrame(tab, fg_color="transparent")
        bar.grid(row=0, column=0, sticky="ew", pady=(4, 8))

        def icon(text, cmd, col):
            return CircleButton(bar, text, cmd, col, 42, 18, ring=False)
        icon("🔍", self.scan, CYAN).pack(side="left", padx=(4, 8))
        icon("+", lambda: AddDialog(self), MAGENTA).pack(side="left", padx=4)
        ghost_button(bar, t("Diagnostica PC"), lambda: DiagDialog(self), 120, 32).pack(side="right", padx=4)
        ghost_button(bar, t("Importa"), self.import_backup, 86, 32).pack(side="right", padx=4)
        ghost_button(bar, t("Esporta"), self.export_backup, 86, 32).pack(side="right", padx=4)
        self.list = ctk.CTkScrollableFrame(tab, fg_color="transparent", corner_radius=0,
                                           scrollbar_button_color=LINE, scrollbar_button_hover_color=CYAN)
        self.list.grid(row=1, column=0, sticky="nsew")
        for c in range(3):
            self.list.columnconfigure(c, weight=1, uniform="cards")
        self.detail = None
        self.rebuild_cards()

    def build_settings_tabs(self):
        c = self.cfg

        def clear(name, scroll=False):
            tab = self.tabs.tab(t(name))
            for w in tab.winfo_children():
                w.destroy()
            tab.columnconfigure(0, weight=1)
            if scroll:          # schede lunghe: contenuto scorrevole
                tab.rowconfigure(0, weight=1)
                sf = ctk.CTkScrollableFrame(tab, fg_color="transparent", scrollbar_button_color=LINE,
                                            scrollbar_button_hover_color=CYAN)
                sf.grid(row=0, column=0, sticky="nsew")
                sf.columnconfigure(0, weight=1)
                return sf
            return tab

        # Schermo
        tab = clear("Schermo", scroll=True)
        items = [
            (t("Intensità generale"), 0, 100, c.master, lambda v: self._gset("master", int(v)), 100, "{:.0f}", CYAN,
             t("Alza o abbassa tutte le luci insieme (vale anche per Musica, Lavoro e Relax).")),
            (t("Saturazione"), 0.5, 2.0, c.saturation, lambda v: self._gset("saturation", float(v)), 15, "{:.1f}",
             VIOLET, t("1.0 = colori come sullo schermo. Più alto = più vivi.")),
            (t("Correzione colore LED"), 1.0, 2.8, c.gamma, lambda v: self._gset("gamma", float(v)), 18, "{:.1f}",
             MAGENTA, t("Luci troppo chiare/slavate → alza; troppo cupe → abbassa.")),
            (t("Soglia nero"), 0, 60, c.black_threshold, lambda v: self._gset("black_threshold", int(v)), 60,
             "{:.0f}", MUTED, t("Sotto questa luminosità lo schermo è considerato nero.")),
            (t("FPS cattura"), 5, 60, c.fps, lambda v: self._gset("fps", int(v)), 55, "{:.0f}", MUTED,
             t("Quante volte al secondo viene letto lo schermo.")),
        ]
        for i, (label, a, b, val, cb, steps, fmt, col, h) in enumerate(items):
            Slider(tab, label, a, b, val, cb, steps, fmt, col, h).grid(row=i, column=0, sticky="ew", padx=10,
                                                                        pady=(10 if i == 0 else 4, 0))
        prow = ctk.CTkFrame(tab, fg_color="transparent")
        prow.grid(row=len(items) + 1, column=0, sticky="w", padx=10, pady=(14, 0))
        ctk.CTkLabel(prow, text=t("Prestazioni"), width=160, anchor="w", text_color=TEXT, font=font(12)).pack(side="left")
        to_perf = {t(k): k for k in core.PERF}
        seg = ctk.CTkSegmentedButton(prow, values=list(to_perf), command=lambda v: self._gset("perf", to_perf[v]),
                                     selected_color=dim(CYAN, 0.45), selected_hover_color=dim(CYAN, 0.6),
                                     unselected_color=PANEL, unselected_hover_color=CARD_HI, fg_color=PANEL,
                                     text_color=TEXT, font=font(12))
        seg.set(t(c.perf if c.perf in core.PERF else "Bilanciata"))
        seg.pack(side="left", padx=8)
        hint(tab, t("Leggera: per PC poco potenti o portatili (max 15 aggiornamenti/s). Bilanciata: consigliata. "
                  "Massima: reazione più rapida, usa più CPU. In tutti i casi, quando lo schermo è fermo l'app "
                  "rallenta da sola."), 10).grid(row=len(items) + 2, column=0, sticky="w", padx=12)
        crow = ctk.CTkFrame(tab, fg_color="transparent")
        crow.grid(row=len(items) + 3, column=0, sticky="w", padx=10, pady=(14, 0))
        ctk.CTkLabel(crow, text=t("Metodo colore"), width=160, anchor="w", text_color=TEXT, font=font(12)).pack(
            side="left")
        to_meth = {t("Dominante (preciso)"): "dominante", t("Media"): "media"}
        cm = ctk.CTkSegmentedButton(crow, values=list(to_meth), command=lambda v: self._gset("color_method", to_meth[v]),
                                    selected_color=dim(CYAN, 0.45), selected_hover_color=dim(CYAN, 0.6),
                                    unselected_color=PANEL, unselected_hover_color=CARD_HI, fg_color=PANEL,
                                    text_color=TEXT, font=font(12))
        cm.set(t("Media") if c.color_method == "media" else t("Dominante (preciso)"))
        cm.pack(side="left", padx=8)
        neon_button(crow, t("TEST COLORI"), self.color_test, MAGENTA, 130, 30).pack(side="left", padx=12)
        hint(tab, t("Dominante: ogni luce prende il colore che prevale nella sua zona (un cielo blu con un dettaglio "
                    "arancione resta blu). Media: mescola tutti i colori della zona, più morbido ma può creare tinte "
                    "che sullo schermo non ci sono. «Test colori» mostra colori puri a tutto schermo per confrontare "
                    "luci e monitor."), 10).grid(row=len(items) + 4, column=0, sticky="w", padx=12)
        mrow = ctk.CTkFrame(tab, fg_color="transparent")
        mrow.grid(row=len(items), column=0, sticky="w", padx=10, pady=(12, 0))
        ctk.CTkLabel(mrow, text="Monitor", width=160, anchor="w", text_color=TEXT, font=font(12)).pack(side="left")
        mons = self._monitor_list()
        mon = option(mrow, mons, lambda lbl: self._gset("monitor", int(lbl.split()[1])), 260)
        idx = c.monitor - 1
        mon.set(mons[idx] if 0 <= idx < len(mons) else mons[0])
        mon.pack(side="left", padx=8)

        arow = ctk.CTkFrame(tab, fg_color="transparent")
        arow.grid(row=len(items) + 5, column=0, sticky="w", padx=10, pady=(16, 0))
        self.auto_sw = neon_switch(arow, t("Avvia con il computer"), sysint.autostart_enabled(), self._set_autostart,
                                   GREEN)
        self.auto_sw.pack(side="left")
        neon_switch(arow, t("Apri anche OpenRGB"), c.openrgb_launch, lambda v: self._gset("openrgb_launch", v),
                    GREEN).pack(side="left", padx=(24, 0))
        hint(tab, t("All'accensione OpenAmbient parte ridotto a icona e riprende l'ultimo profilo usato. Se OpenRGB, "
                    "iCUE o Synapse partono dopo, le loro luci vengono ricollegate da sole entro pochi secondi."),
             10).grid(row=len(items) + 6, column=0, sticky="w", padx=12)

        orow = ctk.CTkFrame(tab, fg_color="transparent")
        orow.grid(row=len(items) + 7, column=0, sticky="w", padx=10, pady=(16, 0))
        mac = sys.platform == "darwin"
        neon_switch(orow, t("Spegni le luci quando chiudi l'app o spegni il Mac") if mac
                    else t("Spegni le luci quando spegni il PC"), c.off_shutdown,
                    lambda v: self._gset("off_shutdown", v), GREEN).pack(side="left")
        fade = ctk.CTkSegmentedButton(orow, values=["1 s", "2 s", "4 s"],
                                      command=lambda v: self._gset("fade_s", float(v.split()[0])),
                                      selected_color=dim(CYAN, 0.45), selected_hover_color=dim(CYAN, 0.6),
                                      unselected_color=PANEL, unselected_hover_color=CARD_HI, fg_color=PANEL,
                                      text_color=TEXT, font=font(12))
        fade.set(f"{int(c.fade_s) if int(c.fade_s) in (1, 2, 4) else 2} s")
        fade.pack(side="left", padx=(16, 0))
        nxt = len(items) + 8
        if sys.platform == "win32":
            o2 = ctk.CTkFrame(tab, fg_color="transparent")
            o2.grid(row=nxt, column=0, sticky="w", padx=10, pady=(10, 0))
            for key, label in (("off_sleep", t("…in standby")), ("off_lock", t("…quando blocchi il PC (Win+L)")),
                               ("off_display", t("…quando lo schermo si spegne"))):
                neon_switch(o2, label, getattr(c, key), lambda v, k=key: self._gset(k, v), GREEN).pack(
                    side="left", padx=(0, 20))
            nxt += 1
            o3 = ctk.CTkFrame(tab, fg_color="transparent")
            o3.grid(row=nxt, column=0, sticky="w", padx=10, pady=(10, 0))
            neon_switch(o3, t("Chiudendo la finestra resta attivo vicino all'orologio"), c.close_to_tray,
                        lambda v: self._gset("close_to_tray", v), CYAN).pack(side="left")
            nxt += 1
        o4 = ctk.CTkFrame(tab, fg_color="transparent")
        o4.grid(row=nxt, column=0, sticky="w", padx=10, pady=(10, 0))
        neon_switch(o4, t("Avvisami quando c'è una nuova versione"), c.check_updates,
                    lambda v: self._gset("check_updates", v), CYAN).pack(side="left")
        nxt += 1
        hint(tab, t("Le luci si abbassano dolcemente fino a spegnersi. Dopo standby, blocco o schermo spento si "
                    "riaccendono da sole con l'ultimo profilo.") if not mac else
             t("Le luci si abbassano dolcemente fino a spegnersi."), 10).grid(row=nxt, column=0, sticky="w", padx=12)

        self.sync_music_tab()

        # Lavoro e Relax
        tab = clear("Lavoro e Relax")
        hint(tab, t("💼 Lavoro e 🌙 Relax fermano gli effetti e accendono una luce fissa. "
                  "2700 K = calda · 4000 K = neutra · 6500 K = fredda."), 12).grid(
            row=0, column=0, sticky="w", padx=12, pady=(10, 6))
        Slider(tab, t("Lavoro · tonalità (K)"), 2200, 6500, c.work_temp,
               lambda v: self._static_set("work_temp", int(v), "Lavoro"), 43, color=YELLOW).grid(
            row=1, column=0, sticky="ew", padx=10, pady=4)
        Slider(tab, t("Lavoro · intensità"), 10, 100, c.work_bri,
               lambda v: self._static_set("work_bri", int(v), "Lavoro"), 90, color=YELLOW).grid(
            row=2, column=0, sticky="ew", padx=10, pady=4)
        Slider(tab, t("Relax · tonalità (K)"), 2200, 6500, c.relax_temp,
               lambda v: self._static_set("relax_temp", int(v), "Relax"), 43, color=AMBER).grid(
            row=3, column=0, sticky="ew", padx=10, pady=(14, 4))
        Slider(tab, t("Relax · intensità"), 5, 100, c.relax_bri,
               lambda v: self._static_set("relax_bri", int(v), "Relax"), 95, color=AMBER).grid(
            row=4, column=0, sticky="ew", padx=10, pady=4)
        row = ctk.CTkFrame(tab, fg_color="transparent")
        row.grid(row=5, column=0, sticky="w", padx=10, pady=(12, 0))
        ctk.CTkLabel(row, text=t("Barre Govee"), width=160, anchor="w", text_color=TEXT, font=font(12)).pack(side="left")
        gm = labeled_option(row, ["bianche", "spente"], c.work_govee, lambda v: self._gset("work_govee", v), 120,
                            YELLOW)
        gm.pack(side="left", padx=8)

        # Profili personali
        tab = clear("Profili")
        hint(tab, t("Regola le luci come ti piace, poi salvale come profilo personale. "
                  "I profili pronti (Cinema, Gaming…) restano sempre disponibili in alto."), 12).grid(
            row=0, column=0, sticky="w", padx=12, pady=(10, 10))
        r = ctk.CTkFrame(tab, fg_color="transparent")
        r.grid(row=1, column=0, sticky="w", padx=10)
        self.custom_menu = option(r, ["—"], self.activate_profile, 200, MAGENTA)
        self.custom_menu.pack(side="left", padx=(0, 8))
        neon_button(r, t("SALVA ATTUALE"), self.save_profile, MAGENTA, 150).pack(side="left", padx=4)
        ghost_button(r, t("Elimina"), self.delete_profile, 90, 34).pack(side="left", padx=4)
        if self.prof_btns:
            self.refresh_profiles()

    def sync_music_tab(self):
        """La scheda Musica serve solo con il profilo Musica: compare e sparisce da sola."""
        music = t("Musica")
        has = music in self.tabs._name_list
        want = self.cfg.mode == "musica"
        if want and not has:
            self.tabs.insert(1, music)
            self.build_music_tab()
            self.tabs.set(music)
        elif want and has:
            self.build_music_tab()
        elif not want and has:
            if self.tabs.get() == music:
                self.tabs.set(t("Luci"))
            self.tabs.delete(music)

    def build_music_tab(self):
        c = self.cfg
        tab = self.tabs.tab(t("Musica"))
        for w in tab.winfo_children():
            w.destroy()
        tab.columnconfigure(0, weight=1)
        hint(tab, t("Le luci seguono l'audio che esce dal PC (Spotify, YouTube, giochi): pulsano sui bassi e cambiano "
                  "colore a ritmo. Non serve il microfono."), 12).grid(row=0, column=0, sticky="w", padx=12, pady=(10, 8))
        ctk.CTkLabel(tab, text=t("COLORI"), text_color=MUTED, font=font(11, "bold", mono=True)).grid(
            row=1, column=0, sticky="w", padx=12)
        pals = ctk.CTkFrame(tab, fg_color="transparent")
        pals.grid(row=2, column=0, sticky="w", padx=8, pady=(4, 10))
        for i, (name, pal) in enumerate(core.MUSIC_PALETTES.items()):
            sel = name == c.music_palette
            box = ctk.CTkFrame(pals, fg_color=dim(VIOLET, 0.3) if sel else CARD, corner_radius=10,
                               border_width=2 if sel else 1, border_color=VIOLET if sel else LINE)
            box.grid(row=0, column=i, padx=5)
            lbl = ctk.CTkLabel(box, text=t(name).upper(), text_color=TEXT if sel else MUTED, font=font(11, "bold", mono=True))
            lbl.pack(padx=14, pady=(8, 4))
            dots = ctk.CTkFrame(box, fg_color="transparent")
            dots.pack(pady=(0, 10))
            colors = pal or [(255, 0, 0), (255, 200, 0), (0, 255, 80), (0, 160, 255), (190, 0, 255)]
            for col in colors:
                ctk.CTkFrame(dots, width=12, height=12, corner_radius=6, fg_color=hexcolor(col)).pack(side="left", padx=2)
            for w in (box, lbl, dots, *dots.winfo_children()):
                w.bind("<Button-1>", lambda e, n=name: self._set_palette(n))
                w.configure(cursor="hand2")
        Slider(tab, t("Sensibilità"), 0.3, 3.0, c.music_sens, lambda v: self._gset("music_sens", float(v)), 27,
               "{:.1f}", VIOLET, t("Più alta = reagisce anche a volume basso e a più colpi.")).grid(
            row=3, column=0, sticky="ew", padx=10, pady=4)
        Slider(tab, t("Velocità colori"), 0.2, 4.0, c.music_speed, lambda v: self._gset("music_speed", float(v)), 38,
               "{:.1f}", MAGENTA).grid(row=4, column=0, sticky="ew", padx=10, pady=4)
        neon_switch(tab, t("Lampo sui bassi"), c.music_beat, lambda v: self._gset("music_beat", v), VIOLET).grid(
            row=5, column=0, sticky="w", padx=10, pady=(10, 0))

    def _set_palette(self, name):
        self._gset("music_palette", name)
        self.build_music_tab()

    # ---------------------------------------------------------------- helpers
    def _monitor_list(self):
        try:
            import mss
            with mss.mss() as s:
                return [f"Monitor {i}  ({m['width']}×{m['height']})" for i, m in enumerate(s.monitors) if i > 0]
        except Exception:  # noqa: BLE001
            return ["Monitor 1"]

    def set_status(self, text):
        self.status.configure(text=f"> {text}")

    def notify(self, text, color=CYAN, ms=3500):
        """Avviso a scomparsa per le azioni (luce accesa/spenta, backup…)."""
        try:
            self.toast.show(text, color, ms)
        except Exception:  # noqa: BLE001
            self.set_status(text)

    def _gset(self, key, value):
        setattr(self.cfg, key, value)
        self.schedule_save()

    def _static_set(self, key, value, profile):
        setattr(self.cfg, key, value)
        self.schedule_save()
        if self.cfg.profile == profile:
            core.apply_profile(self.cfg, profile)
            job = getattr(self, "_static_job", None)
            if job:
                self.after_cancel(job)
            self._static_job = self.after(400, lambda: threading.Thread(
                target=core.static_light, args=(self.cfg,), daemon=True).start())

    def schedule_save(self):
        if self._save_job:
            self.after_cancel(self._save_job)
        self._save_job = self.after(600, lambda: core.save_config(self.cfg))

    def rebuild_cards(self):
        for c in self.cards + getattr(self, "cards_heads", []):
            c.destroy()
        self.cards = []
        self.cards_heads = []
        if self.empty:
            self.empty.destroy()
            self.empty = None
        if not self.cfg.devices:
            self.empty = ctk.CTkLabel(self.list, text=t("Nessuna luce.\nPremi 🔍 per cercarle o + per aggiungerne una."),
                                      text_color=MUTED, font=font(13, mono=True))
            self.empty.grid(row=0, column=0, columnspan=3, pady=40)
            return
        row = 0
        self.group_toggles = {}
        for key, title in (("room", t("STANZA")), ("pc", t("PC"))):
            devs = [d for d in self.cfg.devices if is_pc_device(d) == (key == "pc")]
            if not devs:
                continue
            head = ctk.CTkFrame(self.list, fg_color="transparent")
            head.grid(row=row, column=0, columnspan=3, sticky="ew", padx=8, pady=(10 if row else 2, 2))
            head.columnconfigure(1, weight=1)
            ctk.CTkLabel(head, text=f"{title}  ·  {len(devs)}", text_color=dim(CYAN, 0.8),
                         font=font(12, "bold", mono=True)).grid(row=0, column=0, sticky="w")
            ctk.CTkFrame(head, height=1, fg_color=LINE).grid(row=0, column=1, sticky="ew", padx=12)
            tg = PowerToggle(head, any(d.enabled for d in devs),
                             lambda v, ds=devs: self.set_group_enabled(ds, v), width=72, height=26)
            tg.grid(row=0, column=2, sticky="e")
            self.group_toggles[key] = (tg, devs)
            self.cards_heads.append(head)
            row += 1
            for i, d in enumerate(devs):
                card = MiniCard(self.list, self, d)
                card.grid(row=row + i // 3, column=i % 3, sticky="ew", pady=7, padx=7)
                self.cards.append(card)
            row += (len(devs) + 2) // 3

    def known_token(self, kind, addr):
        for d in self.cfg.devices:
            if d.kind == kind and (d.ip == addr or d.url == addr) and d.token:
                return d.token
        return ""

    def add_device(self, d: DeviceConfig) -> bool:
        if any(x.uid == d.uid for x in self.cfg.devices):
            return False
        for k, v in core.kind_settings(self.cfg.profile, d.kind).items():
            setattr(d, k, v)
        self.cfg.devices.append(d)
        return True

    # ---------------------------------------------------------------- backup
    def export_backup(self):
        """Salva luci, profili e impostazioni in un file da reimportare (es. su un PC nuovo)."""
        from tkinter import filedialog
        path = filedialog.asksaveasfilename(
            parent=self, title=t("Esporta configurazione"), defaultextension=".json",
            initialfile=f"OpenAmbient-backup-{time.strftime('%Y-%m-%d')}.json",
            filetypes=[(t("Backup OpenAmbient"), "*.json")])
        if not path:
            return
        try:
            n = core.export_config(self.cfg, path)
            self.notify(t("Esportate {n} luci e le impostazioni in {f}. Contiene le chiavi di abbinamento: "
                          "tienilo per te.", n=n, f=path.replace("\\", "/").split("/")[-1]), GREEN, 6000)
        except Exception as e:  # noqa: BLE001
            self.set_status(t("Errore: {e}", e=e))

    def import_backup(self):
        """Carica un backup: sostituisce luci, profili e impostazioni e riavvia l'app."""
        from tkinter import filedialog, messagebox
        path = filedialog.askopenfilename(parent=self, title=t("Importa configurazione"),
                                          filetypes=[(t("Backup OpenAmbient"), "*.json"), ("*", "*")])
        if not path:
            return
        try:
            new = core.import_config(path)
        except Exception as e:  # noqa: BLE001
            messagebox.showerror("OpenAmbient", t("Impossibile importare: {e}", e=e), parent=self)
            return
        if not messagebox.askyesno(
                "OpenAmbient",
                t("Il backup contiene {n} luci. Sostituisce le luci, i profili e le impostazioni attuali.\n\n"
                  "Su un PC nuovo controlla poi che gli indirizzi IP delle luci siano gli stessi (🔍 per "
                  "ricercarle) e che OpenRGB abbia le stesse zone.\n\nContinuare?", n=len(new.devices)),
                parent=self):
            return
        self.engine.stop()
        self.cfg = new
        self._restart()             # salva e riapre OpenAmbient con la nuova configurazione

    def set_group_enabled(self, devs, on):
        for d in devs:
            if d.enabled != bool(on):
                self.set_device_enabled(d, on, quiet=True)
        self.notify(t("Tutte le luci accese.") if on else t("Tutte le luci del gruppo spente."))

    def _refresh_group_toggles(self):
        for tg, devs in getattr(self, "group_toggles", {}).values():
            try:
                tg.set(any(d.enabled for d in devs))
            except Exception:  # noqa: BLE001
                pass

    def set_device_enabled(self, d, on, quiet=False):
        """Interruttore ON/OFF di una luce: la spegne o la riaccende davvero, subito."""
        d.enabled = bool(on)
        self.schedule_save()
        if self.engine.running:
            self.engine.set_enabled(d, on)
        elif on and self.cfg.mode == "statico":
            threading.Thread(target=core.static_light, args=(self.cfg,), kwargs={"only": [d]}, daemon=True).start()
        else:
            threading.Thread(target=core.device_power, args=(d, on), daemon=True).start()
        for c in self.cards:
            if c.dev is d:
                c.refresh()
        self._refresh_group_toggles()
        if hasattr(self, "room_map"):
            self.room_map.redraw()
        if not quiet:
            name = d.name or d.ip
            self.notify(t("{name} accesa.", name=name) if on else t("{name} spenta.", name=name),
                        GREEN if on else MUTED)

    def devices_changed(self):
        self.rebuild_cards()
        if hasattr(self, "room_map"):
            self.room_map.redraw()
        core.save_config(self.cfg)
        if self.engine.running:
            self.restart_engine()

    # ---------------------------------------------------------------- profili
    def update_mode_label(self):
        """Descrizione accanto a START: cosa succede premendolo con il profilo attivo."""
        if not hasattr(self, "mode_lbl"):
            return
        mode = self.cfg.mode
        if mode == "statico":
            text, col = t("LUCE FISSA · niente sync"), AMBER
        elif mode == "musica":
            text, col = t("SYNC MUSICA ›"), MAGENTA
        else:
            text, col = t("SYNC SCHERMO ›"), CYAN
        self.mode_lbl.configure(text=text, text_color=col)

    def refresh_profiles(self):
        self.update_mode_label()
        for name, b in self.prof_btns.items():
            col = PROFILE_COLORS.get(name, CYAN)
            active = name == self.cfg.profile
            b.set_active(active)
            self.prof_labels[name].configure(text_color=col if active else dim(col, 0.45),
                                             font=font(12 if active else 11, "bold", mono=True))
        customs = core.custom_profile_names(self.cfg)
        if hasattr(self, "custom_menu"):
            self.custom_menu.configure(values=customs or ["—"])
            self.custom_menu.set(self.cfg.profile if self.cfg.profile in customs else "—")
        p = core.BUILTIN_PROFILES.get(self.cfg.profile)
        self.prof_desc.configure(text=t(p["desc"]) if p else t("Profilo personale «{name}».", name=self.cfg.profile))
        if hasattr(self, "tabs"):
            self.sync_music_tab()

    def activate_profile(self, name):
        if name == "—":
            return
        seg_before = [d.segment_mode for d in self.cfg.devices]
        core.apply_profile(self.cfg, name)
        self.refresh_profiles()
        self.rebuild_cards()
        self.build_settings_tabs()
        core.save_config(self.cfg)
        if self.cfg.mode == "statico":
            self.stop_engine()
            threading.Thread(target=core.static_light, args=(self.cfg,), daemon=True).start()
            self.set_status(t("{name}: luce fissa {k} K al {b}%.", name=t(name), k=self.cfg.static_temp, b=self.cfg.static_bri))
        elif self.engine.running:
            self.restart_engine()
        else:
            self.start_engine()
        del seg_before

    def save_profile(self):
        name = ctk.CTkInputDialog(text=t("Nome del profilo:"), title=t("Salva profilo")).get_input()
        if not name or not name.strip():
            return
        name = name.strip()
        if name in core.BUILTIN_PROFILES or name == "—":
            self.set_status(t("Questo nome è già usato da un profilo pronto: scegline un altro."))
            return
        self.cfg.profiles[name] = core.snapshot_profile(self.cfg)
        self.cfg.profile = name
        core.save_config(self.cfg)
        self.refresh_profiles()
        self.set_status(t("Profilo «{name}» salvato.", name=name))

    def delete_profile(self):
        name = self.custom_menu.get()
        if name not in self.cfg.profiles:
            self.set_status(t("Scegli prima un tuo profilo dal menu."))
            return
        self.cfg.profiles.pop(name, None)
        if self.cfg.profile == name:
            self.cfg.profile = core.DEFAULT_PROFILE
        core.save_config(self.cfg)
        self.refresh_profiles()
        self.set_status(t("Profilo «{name}» eliminato.", name=name))

    # ---------------------------------------------------------------- azioni
    def remove_device(self, dev):
        if self.detail is not None and self.detail.dev is dev:
            self.detail.destroy()
            self.detail = None
        self.cfg.devices.remove(dev)
        self.devices_changed()

    def scan(self):
        self.set_status(t("Ricerca luci in corso (circa 10 secondi)…"))

        def work():
            err, hubs, found, local = None, [], [], []
            try:
                res, local = core.discover_wiz()
                gov, err = core.discover_govee()
                found = res + gov + brands.discover_direct(local)
                hubs = brands.discover_hubs(local)
                try:
                    import pcsdk
                    names = {"asus": "ASUS Aura", "razer": "Razer Chroma", "logitech": "Logitech G",
                             "corsair": "Corsair iCUE"}
                    for k in pcsdk.detect():
                        if not any(d.kind == k for d in self.cfg.devices):
                            hubs.append({"kind": k, "ip": "", "name": names[k]})
                except Exception:  # noqa: BLE001
                    pass
                try:
                    with socket.create_connection(("127.0.0.1", 6742), timeout=0.3):
                        if not any(d.kind == "openrgb" for d in self.cfg.devices):
                            hubs.append({"kind": "openrgb", "ip": "127.0.0.1", "name": "OpenRGB"})
                except OSError:
                    pass
            except Exception as e:  # noqa: BLE001
                err = t("Errore ricerca: {e}", e=e)
            self.after(0, lambda: self._scan_done(found, hubs, err, local))

        threading.Thread(target=work, daemon=True).start()

    def _scan_done(self, found, hubs, err, local=()):
        added = 0
        for f in found:
            added += self.add_device(DeviceConfig(kind=f["kind"], ip=f["ip"], name=f.get("name", ""),
                                                  light_id=f.get("light_id", "")))
        nets = ", ".join(ip.rsplit(".", 1)[0] + ".x" for ip in local) or t("nessuna rete")
        msg = t("Trovate {n} luci ({added} nuove) · reti: {nets}", n=len(found), added=added, nets=nets)
        new_hubs = [h for h in hubs if h["kind"] in brands.PC_KINDS or h["kind"] == "openrgb"
                    or not self.known_token(h["kind"], h["ip"])]
        if new_hubs:
            msg += t(" · da collegare con «AGGIUNGI»: ") + ", ".join(
                h["name"] + (f" ({h['ip']})" if h["ip"] else "") for h in new_hubs)
        if err:
            msg += " · " + err
        elif not found and not hubs:
            msg += t(" · nessuna risposta: controlla firewall (rete Privata) e le opzioni LAN nelle app.")
        self.set_status(msg)
        if added:
            self.devices_changed()

    def start_engine(self):
        self.engine = core.SyncEngine(self.cfg)
        self.engine.start()
        if getattr(self, "tray", None) is not None:
            self.tray.refresh()
        self.btn.configure(text=t("■  FERMA"), fg_color=MAGENTA, border_color=MAGENTA, hover_color=dim(MAGENTA, 0.75))

    def stop_engine(self):
        self.engine.stop()
        if getattr(self, "tray", None) is not None:
            self.tray.refresh()
        self.btn.configure(text=t("▶  AVVIA"), fg_color=GREEN, border_color=GREEN, hover_color=dim(GREEN, 0.75))

    def toggle(self):
        if self.engine.running:
            self.stop_engine()
            self.set_status(t("fermo"))
        elif self.cfg.mode == "statico":
            threading.Thread(target=core.static_light, args=(self.cfg,), daemon=True).start()
            self.set_status(t("luce fissa {k} K al {b}%.", k=self.cfg.static_temp, b=self.cfg.static_bri))
            self.notify(t("«{name}» è un profilo a luce fissa: START accende solo la luce, senza sync. "
                          "Per le luci che seguono lo schermo scegli Gaming o Cinema, per la musica scegli Musica.",
                          name=t(self.cfg.profile)), AMBER, 9000)
        else:
            self.start_engine()

    def restart_engine(self):
        self.engine.stop()
        self.start_engine()

    def tick(self):
        if self.engine.running:
            music = self.cfg.mode == "musica"
            what = t("musica") if music else t("schermo")
            saving = t(" · risparmio (schermo fermo)") if getattr(self.engine, "idle", False) and not music else ""
            self.set_status(t("{profile} · sync {what}", profile=t(self.cfg.profile).lower(), what=what) + saving)
            self._live_blink = int(time.monotonic() * 1.5) % 2 == 0
            fps = self.engine.measured_fps
            self.live.configure(text=("●" if self._live_blink or fps < 1 else "○") + f"  LIVE · {fps:.0f} fps",
                                text_color=GREEN if fps >= 5 else AMBER)
            for card in self.cards:
                p = self.engine.preview.get(id(card.dev))
                if p:
                    card.update_preview(*p)
            if self.detail is not None:
                p = self.engine.preview.get(id(self.detail.dev))
                if p:
                    try:
                        self.detail.card.update_preview(*p)
                    except Exception:  # noqa: BLE001
                        self.detail = None
        elif self.btn.cget("text").startswith("■"):
            self.stop_engine()
            self.set_status(self.engine.status)
        if not self.engine.running and self.live.cget("text"):
            self.live.configure(text="")
            for card in self.cards:
                if card.dev.enabled:
                    card.clear_preview()
        if hasattr(self, "room_map"):
            self.room_map.update_live(self.engine.preview if self.engine.running else {})
        self.after(100 if self.engine.running else 250, self.tick)

    # ------------------------------------------------------------------ avvisi
    SOFTWARE = {"corsair": "iCUE (con «Abilita SDK»)", "razer": "Razer Synapse", "logitech": "Logitech G HUB",
                "asus": "Armoury Crate"}

    def _orgb_devices(self):
        return [d for d in self.cfg.devices if d.enabled and d.kind == "openrgb"]

    def check_warnings(self):
        """Ogni 3 secondi: OpenRGB è aperto? ci sono luci che non rispondono? (controllo in background)"""
        def work():
            devs = self._orgb_devices()
            up = brands.openrgb_running(devs[0].ip or "127.0.0.1") if devs else None
            self.after(0, lambda: self._show_warnings(up))
        threading.Thread(target=work, daemon=True).start()
        self.after(3000, self.check_warnings)

    def _show_warnings(self, orgb_up):
        lines, need_orgb = [], False
        devs = self._orgb_devices()
        if devs and orgb_up is False:
            need_orgb = True
            names = ", ".join(d.name for d in devs[:3]) + ("…" if len(devs) > 3 else "")
            lines.append(t("OpenRGB non è aperto (o il suo server è spento): {names} restano spente. Aprilo e "
                           "attiva «SDK Server → Start Server»: le luci si collegano da sole.", names=names))
        # luce fissa: quando OpenRGB torna disponibile riapplica il colore
        if devs and orgb_up and self._orgb_up is False and self.cfg.mode == "statico":
            threading.Thread(target=core.static_light, args=(self.cfg,), daemon=True).start()
        self._orgb_up = orgb_up
        others = [d for d in (self.engine.pending if self.engine.running else []) if d.kind != "openrgb"]
        by_sw = {}
        for d in others:
            by_sw.setdefault(t(self.SOFTWARE[d.kind]) if d.kind in self.SOFTWARE else "", []).append(d.name or d.kind)
        for sw, names in by_sw.items():
            if sw:
                lines.append(t("{sw} non risponde: {names}. Aprilo, le luci si collegano da sole.", sw=sw,
                               names=", ".join(names)))
            else:
                lines.append(t("Non raggiungibili in rete: {names}. Controlla che siano accese e sulla stessa rete.",
                               names=", ".join(names)))
        if lines:
            self.warn_lbl.configure(text="⚠  " + "\n⚠  ".join(lines))
            if need_orgb:
                path = brands.find_openrgb(self.cfg.openrgb_path)
                self.warn_btn.configure(text=t("APRI OPENRGB") if path else t("TROVA OPENRGB…"))
                self.warn_btn.grid()
            else:
                self.warn_btn.grid_remove()
            self.warn.grid(row=2, column=0, columnspan=3, sticky="ew", pady=(8, 0))
        else:
            self.warn.grid_remove()

    def open_openrgb(self):
        path = brands.find_openrgb(self.cfg.openrgb_path)
        if not path:
            from tkinter import filedialog
            path = filedialog.askopenfilename(title=t("Dove si trova OpenRGB?"),
                                              filetypes=[("OpenRGB", "OpenRGB*.exe OpenRGB.app"), ("*", "*")])
            if not path:
                return
            self.cfg.openrgb_path = path
            self.schedule_save()
        try:
            brands.launch_openrgb(path)
            self._orgb_launched = True
            self.set_status(t("Apro OpenRGB… le luci si collegano appena è pronto."))
        except Exception as e:  # noqa: BLE001
            self.set_status(t("Errore: {e}", e=e))

    def _auto_open_openrgb(self):
        if self.cfg.openrgb_launch and self._orgb_devices() and not brands.openrgb_running():
            path = brands.find_openrgb(self.cfg.openrgb_path)
            if path:
                try:
                    brands.launch_openrgb(path)
                    self._orgb_launched = True
                except Exception:  # noqa: BLE001
                    pass

    def _set_autostart(self, on):
        try:
            sysint.set_autostart(bool(on))
            self.set_status(t("Avvio automatico attivo.") if on else t("Avvio automatico disattivato."))
        except Exception as e:  # noqa: BLE001
            self.set_status(t("Errore: {e}", e=e))

    def _autostart_resume(self):
        """Avvio automatico: riprende l'ultimo profilo senza toccare niente."""
        if self.cfg.mode == "statico":
            for delay in (0, 20000, 60000):      # riapplica: i programmi delle periferiche possono partire dopo
                self.after(delay, lambda: threading.Thread(target=core.static_light, args=(self.cfg,),
                                                           daemon=True).start())
            self.set_status(t("luce fissa {k} K al {b}%.", k=self.cfg.static_temp, b=self.cfg.static_bri))
        elif not self.engine.running:
            self.start_engine()

    def color_test(self):
        """Colori puri a tutto schermo sul monitor catturato: per confrontare luci e schermo e regolarle."""
        ColorTest(self)

    # ---------------------------------------------------------------- aggiornamenti
    def check_update(self):
        """Una volta all'avvio, in background: c'è una Release più nuova su GitHub? (vedi updates.py)"""
        if not self.cfg.check_updates:
            return
        import updates

        def work():
            ver = updates.newer_than(APP_VERSION)
            if ver and ver != self.cfg.skip_version:
                self.after(0, lambda: self._show_update(ver))
        threading.Thread(target=work, daemon=True).start()

    def _show_update(self, ver):
        self._upd_ver = ver
        self.upd_lbl.configure(text=t("È disponibile OpenAmbient v{new} (hai la v{cur}). Scarica lo zip, chiudi "
                                      "OpenAmbient e sostituisci la cartella: le impostazioni restano.",
                                      new=ver, cur=APP_VERSION))
        self.upd.grid(row=3, column=0, columnspan=3, sticky="ew", pady=(8, 0))

    def open_update_page(self):
        import webbrowser
        import updates
        webbrowser.open(updates.RELEASES_URL)            # link fisso: la pagina ufficiale delle Release

    def skip_update(self):
        if self._upd_ver:
            self._gset("skip_version", self._upd_ver)
        self.upd.grid_remove()

    def set_language(self, label):
        code = label.lower()
        if code == i18n.LANG:
            return
        self.cfg.lang = code
        self.set_status(t("La lingua cambia al riavvio: riapro OpenAmbient…"))
        self.after(300, self._restart)

    def _restart(self):
        import os
        import subprocess
        import sys
        self.engine.stop()
        core.save_config(self.cfg)
        if getattr(sys, "frozen", False):
            cmd = [sys.executable, "--restart"]
        else:
            cmd = [sys.executable, os.path.abspath(__file__), "--restart"]
        if getattr(self, "tray", None) is not None:
            self.tray.stop()
        if self.lock is not None:
            self.lock.release()          # la nuova copia può prendere il lucchetto
        subprocess.Popen(cmd, close_fds=True)
        self.destroy()

    def on_close(self):
        """X della finestra: con l'icona vicino all'orologio la finestra si nasconde e le luci continuano."""
        if getattr(self, "tray", None) is not None and self.tray.ok and self.cfg.close_to_tray:
            self.withdraw()
            if not self.cfg.tray_hint_shown:
                self.cfg.tray_hint_shown = True
                self.schedule_save()
                self.tray.notify(t("OpenAmbient continua a funzionare qui. Clic destro sull'icona per "
                                   "fermarlo o uscire."))
            return
        self.quit_app()

    def quit_app(self):
        self.engine.stop()
        core.save_config(self.cfg)
        if getattr(self, "tray", None) is not None:
            self.tray.stop()
        if self.lock is not None:
            self.lock.release()
        self.destroy()

    def show_window(self):
        self.deiconify()
        self.lift()
        self.attributes("-topmost", True)
        self.after(400, lambda: self.attributes("-topmost", False))
        self.focus_force()

    # ---------------------------------------------------------------- spegnimento del PC
    OFF_EVENTS = {"shutdown": "off_shutdown", "sleep": "off_sleep", "lock": "off_lock", "display_off": "off_display"}
    ON_EVENTS = {"resume": "sleep", "unlock": "lock", "display_on": "display_off"}

    def _fade_for(self, ev):
        return {"shutdown": self.cfg.fade_s, "sleep": 0.8}.get(ev, 1.5)   # in standby Windows aspetta poco

    def _system_event(self, ev):
        """Chiamato dalla finestra invisibile degli eventi di sistema (thread separato)."""
        if ev in self.OFF_EVENTS:
            if not getattr(self.cfg, self.OFF_EVENTS[ev], False):
                return
            first = not self._off_reasons
            self._off_reasons.add(ev)
            if first or ev == "shutdown":
                self._lights_off(self._fade_for(ev), ev)
        elif ev in self.ON_EVENTS:
            self._off_reasons.discard(self.ON_EVENTS[ev])
            if ev == "resume":
                self._off_reasons.discard("display_off")
            if not self._off_reasons and self._restore:
                what, self._restore = self._restore, None
                delay = 4000 if ev == "resume" else 300     # al risveglio la rete riparte dopo qualche secondo
                self._ui_q.append(lambda: self.after(delay, lambda: self._restore_lights(what)))

    def _lights_off(self, seconds, ev):
        with self._off_mutex:
            if self.engine.running:
                self._restore = self._restore or "engine"
                self.engine.stop(fade=seconds)
                self._ui_q.append(self._show_stopped)
            elif self.cfg.mode == "statico":
                self._restore = self._restore or "static"
                bri = self.cfg.static_bri * self.cfg.master / 100 if self.cfg.master else self.cfg.static_bri
                core.lights_off(self.cfg, seconds, (self.cfg.static_temp, bri))
            elif ev == "shutdown":
                core.lights_off(self.cfg, 0)
            if ev == "shutdown":
                try:
                    core.save_config(self.cfg)
                except Exception:  # noqa: BLE001
                    pass

    def _show_stopped(self):
        self.btn.configure(text=t("▶  AVVIA"), fg_color=GREEN, border_color=GREEN, hover_color=dim(GREEN, 0.75))
        self.set_status(t("luci spente (PC in pausa)."))
        self.notify(t("luci spente (PC in pausa)."), MUTED)

    def _restore_lights(self, what):
        if self._off_reasons:
            self._restore = self._restore or what
            return
        if what == "engine" and not self.engine.running:
            self.start_engine()
            self.set_status(t("luci riaccese."))
        elif what == "static":
            threading.Thread(target=core.static_light, args=(self.cfg,), daemon=True).start()
            self.set_status(t("luci riaccese."))

    def _mac_quit(self):
        """macOS: chiusura dell'app o spegnimento del Mac."""
        if self.cfg.off_shutdown:
            self._lights_off(self.cfg.fade_s, "shutdown")
        self.quit_app()

    def poll_commands(self):
        """Comandi da un secondo avvio di OpenAmbient: mostra la finestra o chiudi."""
        while self._ui_q:
            try:
                self._ui_q.pop(0)()
            except Exception:  # noqa: BLE001
                pass
        if self.lock is not None:
            while self.lock.commands:
                cmd = self.lock.commands.pop(0)
                if cmd == "SHOW":
                    self.show_window()
                elif cmd == "QUIT":
                    self.quit_app()
                    return
        self.after(300, self.poll_commands)


class AlreadyOpen(ctk.CTk):
    """Secondo avvio: OpenAmbient è già aperto (o ci sono copie rimaste nei processi)."""

    def __init__(self, lock_held_elsewhere: bool, extra: int):
        sysint.set_app_id()
        super().__init__()
        self.choice = None
        self.title(APP_NAME)
        self.configure(fg_color=BG)
        self.resizable(False, False)
        sysint.apply_icon(self, core.resource_path)
        ctk.CTkLabel(self, text=t("OPENAMBIENT È GIÀ APERTO"), text_color=AMBER,
                     font=font(15, "bold", mono=True)).pack(anchor="w", padx=22, pady=(20, 6))
        msg = t("C'è già una copia di OpenAmbient in esecuzione (magari ridotta a icona o vicino all'orologio).")
        if extra > 1 or not lock_held_elsewhere:
            msg = t("Ci sono {n} copie di OpenAmbient nei processi, anche di versioni precedenti: possono "
                    "comandare le luci insieme e farle sfarfallare.", n=extra)
        hint(self, msg, 12, wrap=440).pack(anchor="w", padx=22)
        row = ctk.CTkFrame(self, fg_color="transparent")
        row.pack(fill="x", padx=22, pady=(18, 20))
        if lock_held_elsewhere:
            neon_button(row, t("MOSTRA QUELLA APERTA"), lambda: self.done("show"), CYAN, 190, 36).pack(side="left")
        neon_button(row, t("CHIUDI LE ALTRE E APRI"), lambda: self.done("close"), GREEN, 200, 36,
                    filled=True).pack(side="left", padx=10)
        ghost = ctk.CTkButton(row, text=t("Annulla"), command=lambda: self.done(None), fg_color="transparent",
                              hover_color=CARD_HI, text_color=MUTED, width=80, height=36, font=font(12))
        ghost.pack(side="right")
        self.protocol("WM_DELETE_WINDOW", lambda: self.done(None))
        self.update_idletasks()
        w, h = self.winfo_reqwidth(), self.winfo_reqheight()
        self.geometry(f"+{(self.winfo_screenwidth() - w) // 2}+{(self.winfo_screenheight() - h) // 3}")
        self.lift()
        self.attributes("-topmost", True)

    def done(self, choice):
        self.choice = choice
        self.destroy()


def _single_instance(auto: bool):
    """Restituisce il lucchetto se questa copia può partire, altrimenti None (e intanto gestisce le altre)."""
    lock = sysint.InstanceLock()
    got = lock.acquire(wait=6.0 if "--restart" in sys.argv else 0.0)
    others = sysint.other_instances()
    if got and not others:
        return lock
    if auto:                      # avvio automatico: se è già aperto non disturba
        lock.release()
        return None
    cfg = core.load_config()
    i18n.set_lang(cfg.lang)
    dlg = AlreadyOpen(lock_held_elsewhere=not got, extra=max(1, len(others)))
    dlg.mainloop()
    if dlg.choice == "show":
        sysint.send_command("SHOW")
        return None
    if dlg.choice == "close":
        lock.release()
        try:
            sysint.close_instances()
        except Exception:  # noqa: BLE001  (mai bloccare l'avvio per questo)
            pass
        if lock.acquire(wait=6.0):
            return lock
        _cannot_close_message()
    lock.release()
    return None


def _cannot_close_message():
    """Un'altra copia non si è lasciata chiudere (di solito: aperta «come amministratore»)."""
    try:
        import tkinter as tk
        from tkinter import messagebox
        root = tk.Tk()
        root.withdraw()
        messagebox.showwarning("OpenAmbient", t(
            "Non riesco a chiudere l'altra copia di OpenAmbient: probabilmente è stata aperta come "
            "amministratore. Chiudila dall'icona vicino all'orologio (tasto destro → Esci) oppure da "
            "Gestione attività, poi riapri OpenAmbient."), parent=root)
        root.destroy()
    except Exception:  # noqa: BLE001
        pass


if __name__ == "__main__":
    auto = "--autostart" in sys.argv
    lock = _single_instance(auto)
    if lock is None:
        sys.exit(0)
    app = App(autostart=auto, lock=lock)
    sysint.refresh_autostart()
    if auto:
        app.after(300, app.withdraw if app.tray.ok and app.cfg.close_to_tray else app.iconify)
        app.after(AUTOSTART_DELAY_MS, app._autostart_resume)
    app.mainloop()
