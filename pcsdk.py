"""OpenAmbient - periferiche del PC tramite i kit ufficiali dei produttori (senza OpenRGB).

- ASUS Aura SDK (Armoury Crate): scheda madre, scheda video ASUS, strisce/ventole ARGB collegate alla scheda madre
- Razer Chroma REST SDK (Razer Synapse): mouse, tastiere, tappetini, cuffie, Chroma Link
- Logitech LED Illumination SDK (Logitech G HUB): mouse e tastiere Logitech G
- Corsair iCUE SDK (iCUE): RAM, ventole, dissipatori, periferiche Corsair

Ognuno richiede che il software del produttore sia installato e in esecuzione.
"""
from __future__ import annotations

from i18n import t
import ctypes
import json
import os
import queue
import threading
import time
import urllib.request

KINDS = {"asus", "razer", "logitech", "corsair"}
RAZER_TYPES = {"mouse": "Mouse Razer", "keyboard": "Tastiera Razer", "mousepad": "Tappetino Razer",
               "headset": "Cuffie Razer", "chromalink": "Chroma Link (altri dispositivi)", "keypad": "Keypad Razer"}


def _clamp(v):
    return int(max(0, min(255, v)))


class _Worker:
    """Thread dedicato: esegue i comandi tenendo solo l'ultimo per ogni chiave.
    Serve anche per COM (Aura), che va usato sempre dallo stesso thread."""

    def __init__(self, init=None):
        self._pending = {}
        self._calls = queue.Queue()
        self._lock = threading.Lock()
        self._ev = threading.Event()
        self.error = None
        self.ready = threading.Event()
        self._init = init
        threading.Thread(target=self._run, daemon=True).start()

    def submit(self, key, fn):
        with self._lock:
            self._pending[key] = fn
        self._ev.set()

    def call(self, fn, timeout=8.0):
        """Esegue fn nel thread e ne ritorna il risultato (o rilancia l'errore)."""
        box = queue.Queue()
        self._calls.put((fn, box))
        self._ev.set()
        ok, val = box.get(timeout=timeout)
        if not ok:
            raise val
        return val

    def _run(self):
        try:
            if self._init:
                self._init()
        except Exception as e:  # noqa: BLE001
            self.error = e
        self.ready.set()
        while True:
            self._ev.wait(0.5)
            self._ev.clear()
            while not self._calls.empty():
                fn, box = self._calls.get()
                try:
                    if self.error:
                        raise self.error
                    box.put((True, fn()))
                except Exception as e:  # noqa: BLE001
                    box.put((False, e))
            with self._lock:
                jobs, self._pending = list(self._pending.values()), {}
            for fn in jobs:
                if self.error:
                    break
                try:
                    fn()
                except Exception as e:  # noqa: BLE001
                    self.last_error = e


# =========================================================================== ASUS Aura

class AuraBackend:
    _inst = None

    @classmethod
    def get(cls):
        if cls._inst is None:
            cls._inst = AuraBackend()
        return cls._inst

    def __init__(self):
        self.sdk = None
        self.devs = {}
        self.w = _Worker(self._init)
        self.w.ready.wait(25)
        if self.w.error:
            AuraBackend._inst = None
            raise OSError(t("ASUS Aura non disponibile ({e})", e=self.w.error))

    # tipi del kit Aura: 0 = tutti; poi scheda madre, strisce/ARGB della scheda madre, GPU, RAM, ecc.
    AURA_TYPES = [0, 0x00010000, 0x00011000, 0x00012000, 0x00020000, 0x00070000, 0x00080000, 0x00090000]

    @staticmethod
    def _iter(coll):
        """Legge una collezione COM provando i due modi previsti dal kit (Count/Item e iterazione)."""
        items = []
        try:
            n = int(coll.Count)
            for i in range(n):
                try:
                    items.append(coll.Item(i))
                except Exception:  # noqa: BLE001
                    items.append(coll(i))
        except Exception:  # noqa: BLE001
            pass
        if not items:
            try:
                items = list(coll)
            except Exception:  # noqa: BLE001
                pass
        return items

    def _init(self):
        import pythoncom
        import win32com.client.dynamic          # dinamico: evita la cache "gencache" che a volte si corrompe
        pythoncom.CoInitialize()
        self.debug = []
        try:
            self.sdk = win32com.client.dynamic.Dispatch("aura.sdk.1")
        except Exception as e:  # noqa: BLE001
            raise OSError(t("componente Aura SDK non registrato: in Armoury Crate installa/aggiorna "
                            "«Aura Sync» e riavvia il PC ({e})", e=e)) from e
        for attempt in range(4):                 # Armoury Crate a volte impiega qualche secondo a rispondere
            try:
                self.sdk.SwitchMode()            # prende il controllo dei LED
            except Exception as e:  # noqa: BLE001
                self.debug.append(f"SwitchMode: {e}")
            time.sleep(1.0 + attempt)
            seen = set()
            for typ in self.AURA_TYPES:
                try:
                    devs = self._iter(self.sdk.Enumerate(typ))
                except Exception as e:  # noqa: BLE001
                    self.debug.append(f"Enumerate(0x{typ:X}): {e}")
                    continue
                self.debug.append(f"#{attempt + 1} · Enumerate(0x{typ:X}) → {len(devs)}")
                for d in devs:
                    try:
                        name = str(d.Name)
                        n_led = int(d.Lights.Count)
                    except Exception as e:  # noqa: BLE001
                        self.debug.append(t("  dispositivo illeggibile: {e}", e=e))
                        continue
                    sig = (name, n_led)
                    if sig in seen:
                        continue
                    seen.add(sig)
                    self.devs[f"{name}#{len(self.devs)}"] = d
                if typ == 0 and devs:
                    break
            if self.devs:
                return
        raise OSError(t("Armoury Crate non espone dispositivi al kit Aura · ") + " | ".join(self.debug[-6:]))

    @staticmethod
    def _light(lights, i):
        try:
            return lights(i)
        except Exception:  # noqa: BLE001
            return lights.Item(i)

    def names(self):
        return self.w.call(lambda: [(k, k.split("#")[0], self.devs[k].Lights.Count) for k in self.devs])

    def set_colors(self, key, colors):
        def job():
            d = self.devs[key]
            lights = d.Lights
            n, m = lights.Count, len(colors)
            for i in range(n):
                r, g, b = colors[min(m - 1, i * m // max(1, n))]
                self._light(lights, i).Color = (_clamp(b) << 16) | (_clamp(g) << 8) | _clamp(r)  # 0x00BBGGRR
            d.Apply()
        self.w.submit(key, job)


class AuraLight:
    linear_output = True
    supports_segments = True
    segment_mode = False

    def __init__(self, cfg):
        self.key = cfg.light_id
        self.be = AuraBackend.get()

    def start(self, cfg):
        self.segment_mode = cfg.segment_mode

    def set_color(self, rgb, brightness, extra=None):
        k = max(0.0, min(1.0, brightness / 100.0))
        self.be.set_colors(self.key, [[c * k for c in rgb]])

    def set_segments(self, colors, brightness):
        k = max(0.0, min(1.0, brightness / 100.0))
        self.be.set_colors(self.key, [[c * k for c in col] for col in colors])

    def power(self, on):
        if not on:
            self.be.set_colors(self.key, [[0, 0, 0]])

    def set_white(self, kelvin, brightness):
        from brands import kelvin_to_rgb
        self.set_color(kelvin_to_rgb(kelvin), brightness)

    def stop(self):
        pass

    def close(self):
        pass


# =========================================================================== Razer Chroma

class RazerBackend:
    _inst = None
    BASE = "http://localhost:54235/razer/chromasdk"

    @classmethod
    def get(cls):
        if cls._inst is None or not cls._inst.alive:
            cls._inst = RazerBackend()
        return cls._inst

    def __init__(self):
        self.uri = None
        self.alive = False
        self.w = _Worker(self._init)
        self.w.ready.wait(10)
        if self.w.error:
            raise OSError(t("Razer Chroma non disponibile ({e}). Serve Razer Synapse aperto.", e=self.w.error))
        threading.Thread(target=self._heartbeat, daemon=True).start()

    @staticmethod
    def _req(method, url, body=None):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(url, data=data, method=method, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=3) as r:
            txt = r.read().decode()
        return json.loads(txt) if txt.strip() else None

    def _init(self):
        res = self._req("POST", self.BASE, {
            "title": "OpenAmbient", "description": "Luci sincronizzate con schermo e musica",
            "author": {"name": "OpenAmbient", "contact": "github"},
            "device_supported": list(RAZER_TYPES), "category": "application"})
        self.uri = res["uri"]
        self.alive = True
        time.sleep(1.5)            # Synapse ha bisogno di un attimo prima di accettare effetti

    def _heartbeat(self):
        while self.alive:
            try:
                self._req("PUT", f"{self.uri}/heartbeat")
            except Exception:  # noqa: BLE001
                self.alive = False
                break
            time.sleep(1.0)

    def set_color(self, dtype, rgb):
        r, g, b = (_clamp(c) for c in rgb)
        body = {"effect": "CHROMA_STATIC", "param": {"color": (b << 16) | (g << 8) | r}}   # BGR
        self.w.submit(dtype, lambda: self._req("PUT", f"{self.uri}/{dtype}", body))

    def release(self):
        if self.alive:
            self.alive = False
            try:
                self._req("DELETE", self.uri)
            except Exception:  # noqa: BLE001
                pass
            RazerBackend._inst = None


class RazerLight:
    linear_output = True
    supports_segments = False
    segment_mode = False

    def __init__(self, cfg):
        self.dtype = cfg.light_id or "mouse"
        self.be = RazerBackend.get()

    def start(self, cfg):
        pass

    def set_color(self, rgb, brightness, extra=None):
        k = max(0.0, min(1.0, brightness / 100.0))
        self.be.set_color(self.dtype, [c * k for c in rgb])

    def power(self, on):
        if not on:
            self.be.set_color(self.dtype, (0, 0, 0))

    def set_white(self, kelvin, brightness):
        from brands import kelvin_to_rgb
        self.set_color(kelvin_to_rgb(kelvin), brightness)

    def stop(self):
        pass

    def close(self):
        pass


# =========================================================================== Logitech G

def _logitech_dll_path():
    try:
        import winreg
        for root in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
            try:
                with winreg.OpenKey(root, r"SOFTWARE\Classes\CLSID\{a6519e67-7632-4375-afdf-caa889744403}"
                                          r"\ServerBinary") as k:
                    p = winreg.QueryValueEx(k, None)[0]
                    if p and os.path.exists(p):
                        return p
            except OSError:
                pass
    except ImportError:
        pass
    for p in (r"C:\Program Files\LGHUB\sdk_legacy_led_x64.dll",
              os.path.join(os.path.dirname(os.path.abspath(__file__)), "LogitechLedEnginesWrapper.dll")):
        if os.path.exists(p):
            return p
    return None


class LogitechBackend:
    _inst = None

    @classmethod
    def get(cls):
        if cls._inst is None:
            cls._inst = LogitechBackend()
        return cls._inst

    def __init__(self):
        self.lib = None
        self.w = _Worker(self._init)
        self.w.ready.wait(10)
        if self.w.error:
            LogitechBackend._inst = None
            raise OSError(t("Logitech non disponibile ({e}). Serve Logitech G HUB installato e aperto.", e=self.w.error))

    def _init(self):
        path = _logitech_dll_path()
        if not path:
            raise OSError(t("SDK LED di G HUB non trovato"))
        self.lib = ctypes.CDLL(path)
        ok = False
        try:
            ok = self.lib.LogiLedInitWithName(ctypes.c_wchar_p("OpenAmbient"))
        except AttributeError:
            pass
        if not ok:
            ok = self.lib.LogiLedInit()
        if not ok:
            raise OSError(t("G HUB non risponde (è aperto?)"))
        time.sleep(0.5)
        try:
            self.lib.LogiLedSetTargetDevice(0x7)     # tutti: monocolore, RGB, per-tasto
        except AttributeError:
            pass

    def set_color(self, rgb):
        r, g, b = (int(max(0, min(100, c / 2.55))) for c in rgb)      # l'SDK usa percentuali 0-100
        self.w.submit("all", lambda: self.lib.LogiLedSetLighting(r, g, b))

    def release(self):
        try:
            self.w.call(lambda: self.lib.LogiLedShutdown())
        except Exception:  # noqa: BLE001
            pass
        LogitechBackend._inst = None


class LogitechLight:
    linear_output = True
    supports_segments = False
    segment_mode = False

    def __init__(self, cfg):
        self.be = LogitechBackend.get()

    def start(self, cfg):
        pass

    def set_color(self, rgb, brightness, extra=None):
        k = max(0.0, min(1.0, brightness / 100.0))
        self.be.set_color([c * k for c in rgb])

    def power(self, on):
        if not on:
            self.be.set_color((0, 0, 0))

    def set_white(self, kelvin, brightness):
        from brands import kelvin_to_rgb
        self.set_color(kelvin_to_rgb(kelvin), brightness)

    def stop(self):
        pass

    def close(self):
        pass


# =========================================================================== Corsair iCUE

CORSAIR_TYPES = {0x80: "RAM", 0x01: "Tastiera", 0x02: "Mouse", 0x04: "Tappetino", 0x08: "Cuffie",
                 0x20: "Ventole", 0x40: "Controller LED", 0x100: "Dissipatore", 0x200: "Scheda madre",
                 0x400: "Scheda video"}


class _CueSession:
    """UNA sola sessione iCUE per tutto il programma. La libreria di Corsair si ricollega da sola quando
    iCUE si apre (anche dopo OpenAmbient, all'accensione del PC) o si riavvia: crearne una nuova a ogni
    tentativo la bloccava e la RAM restava «iCUE non risponde» finché non si riavviava OpenAmbient."""
    _inst = None
    _lock = threading.Lock()
    DEAD = {1, 3, 4}            # Closed, Timeout, ConnectionRefused: la libreria ha smesso di riprovare

    @classmethod
    def get(cls):
        with cls._lock:
            if cls._inst is None:
                cls._inst = _CueSession()
            return cls._inst

    def __init__(self):
        from cuesdk import CueSdk
        self.sdk = CueSdk()
        self.connected = threading.Event()
        self.state = 0
        self.epoch = 0                     # cresce a ogni nuova connessione riuscita
        self._started = False

    def _on_state(self, evt):
        st = int(evt.state.value if hasattr(evt.state, "value") else evt.state)
        self.state = st
        if st == 6:                        # CSS_Connected
            self.epoch += 1
            self.connected.set()
        else:
            self.connected.clear()

    def ensure_connected(self, timeout: float) -> bool:
        if self.connected.is_set():
            return True
        if not self._started or self.state in self.DEAD:
            if self._started:
                try:
                    self.sdk.disconnect()
                except Exception:  # noqa: BLE001
                    pass
            self._cb = self._on_state      # riferimento tenuto vivo: la libreria lo chiama da un suo thread
            self.sdk.connect(self._cb)
            self._started = True
        return self.connected.wait(timeout)


class CorsairBackend:
    _inst = None

    @classmethod
    def get(cls):
        if cls._inst is None:
            cls._inst = CorsairBackend()
        return cls._inst

    def __init__(self):
        self.sdk = None
        self.devs = {}
        self.leds = {}
        self.controlled = set()
        self.w = _Worker(self._init)
        self.w.ready.wait(12)
        if self.w.error:
            CorsairBackend._inst = None
            raise OSError(t("Corsair non disponibile ({e})", e=self.w.error))

    def _init(self):
        from cuesdk import CorsairDeviceFilter, CorsairDeviceType
        sess = _CueSession.get()
        if not sess.ensure_connected(8):
            raise OSError(t("iCUE non risponde: deve essere aperto, con Impostazioni → «Abilita SDK» attivo"))
        self.sdk = sess.sdk
        self._epoch = sess.epoch
        devs, err = self.sdk.get_devices(CorsairDeviceFilter(device_type_mask=CorsairDeviceType.CDT_All))
        for d in devs or []:
            self.devs[d.device_id] = d
            pos, _ = self.sdk.get_led_positions(d.device_id)
            # ordine da sinistra a destra / dall'alto in basso, così i "segmenti" seguono la forma
            self.leds[d.device_id] = [p.id for p in sorted(pos or [], key=lambda p: (p.cx, p.cy))]

    def names(self):
        def run():
            out = []
            for did, d in self.devs.items():
                typ = CORSAIR_TYPES.get(int(d.type.value if hasattr(d.type, "value") else d.type), "Dispositivo")
                out.append((did, f"Corsair · {t(typ)} · {d.model}", len(self.leds.get(did, []))))
            return out
        return self.w.call(run)

    def set_colors(self, did, colors):
        def job():
            from cuesdk import CorsairLedColor
            sess = _CueSession.get()
            if not sess.connected.is_set():
                return                                # iCUE chiuso/riavviato: si ricollega da solo
            if sess.epoch != self._epoch:             # iCUE è ripartito: va richiesto di nuovo il controllo
                self.controlled.clear()
                self._epoch = sess.epoch
            if did not in self.controlled:
                self.sdk.request_control(did, 1)          # 1 = CAL_ExclusiveLightingControl
                self.controlled.add(did)
            ids = self.leds.get(did, [])
            n, m = len(ids), len(colors)
            out = []
            for i, lid in enumerate(ids):
                r, g, b = colors[min(m - 1, i * m // max(1, n))]
                out.append(CorsairLedColor(id=lid, r=_clamp(r), g=_clamp(g), b=_clamp(b), a=255))
            if out:
                self.sdk.set_led_colors(did, out)
        self.w.submit(did, job)


class CorsairLight(AuraLight):
    """Stessa logica di AuraLight (colore unico o per zone), backend iCUE."""

    def __init__(self, cfg):
        self.key = cfg.light_id
        self.be = CorsairBackend.get()


# =========================================================================== elenco / creazione

def make(cfg):
    return {"asus": AuraLight, "razer": RazerLight, "logitech": LogitechLight,
            "corsair": CorsairLight}[cfg.kind](cfg)


def list_devices(kind):
    if kind == "asus":
        out = []
        for key, name, n in AuraBackend.get().names():
            nice = {"Mainboard": t("Scheda madre"), "Mainboard_Master": t("Scheda madre"), "GPU": t("Scheda video"),
                    "VGA": t("Scheda video"), "DRAM": "RAM"}.get(
                name, name.replace("AddressableStrip", t("ARGB (ventole Lian Li / strisce)")))
            out.append({"light_id": key, "name": f"ASUS · {nice} ({n} LED)", "color": True})
        return out
    if kind == "razer":
        RazerBackend.get()                     # verifica che Synapse risponda
        return [{"light_id": key, "name": t(n), "color": True} for key, n in RAZER_TYPES.items()
                if key in ("mouse", "keyboard", "mousepad", "headset", "chromalink")]
    if kind == "logitech":
        LogitechBackend.get()
        return [{"light_id": "all", "name": t("Logitech G (mouse e tastiera)"), "color": True}]
    if kind == "corsair":
        items = CorsairBackend.get().names()
        seen = {}
        out = []
        for did, name, n in items:
            seen[name] = seen.get(name, 0) + 1
            dup = sum(1 for _, nm, _ in items if nm == name) > 1
            out.append({"light_id": did, "name": f"{name}{f' {seen[name]}' if dup else ''} ({n} LED)", "color": True})
        return out
    return []


def detect():
    """Cosa sembra installato su questo PC (senza prendere il controllo delle luci)."""
    found = []
    import socket
    try:
        with socket.create_connection(("127.0.0.1", 54235), timeout=0.3):
            found.append("razer")
    except OSError:
        pass
    if _logitech_dll_path():
        found.append("logitech")
    try:
        import winreg
        winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, r"aura.sdk.1").Close()
        found.append("asus")
    except (ImportError, OSError):
        pass
    try:
        import winreg
        for sub in (r"SOFTWARE\Corsair\iCUE5", r"SOFTWARE\Corsair\iCUE", r"SOFTWARE\Corsair\Corsair Utility Engine"):
            try:
                winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, sub).Close()
                found.append("corsair")
                break
            except OSError:
                pass
    except ImportError:
        if os.path.exists("/Applications/iCUE.app"):           # macOS
            found.append("corsair")
    return found


def diagnostics() -> str:
    """Rapporto passo-passo per capire perché una periferica non viene trovata."""
    import platform
    import socket
    import sys
    out = [f"Python {sys.version.split()[0]} · {platform.platform()}"]
    try:
        out.append(t("Amministratore: {v}", v=t("sì") if ctypes.windll.shell32.IsUserAnAdmin() else "no"))
    except Exception:  # noqa: BLE001
        out.append(t("Amministratore: n/d"))

    out.append("\n— ASUS Aura (Armoury Crate)")
    try:
        import win32com.client  # noqa: F401
        out.append("  pywin32: ok")
    except Exception as e:  # noqa: BLE001
        out.append(t("  pywin32: MANCA ({e}) → riavvia avvia.bat", e=e))
    try:
        import winreg
        winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, r"aura.sdk.1").Close()
        out.append(t("  componente aura.sdk.1: registrato"))
    except Exception:  # noqa: BLE001
        out.append(t("  componente aura.sdk.1: NON registrato → Armoury Crate: installa «Aura Sync» e riavvia"))
    try:
        for key, name, n in AuraBackend.get().names():
            out.append(t("  trovato: {name} ({n} LED)", name=name, n=n))
    except Exception as e:  # noqa: BLE001
        out.append(t("  errore: {e}", e=e))

    out.append("\n— Razer (Synapse)")
    try:
        with socket.create_connection(("127.0.0.1", 54235), timeout=0.5):
            out.append(t("  Chroma SDK: in ascolto"))
    except OSError:
        out.append(t("  Chroma SDK: non risponde (Synapse chiuso o non installato)"))

    out.append("\n— Logitech (G HUB)")
    p = _logitech_dll_path()
    out.append(t("  SDK LED: {p}", p=p or t("non trovato (G HUB non installato?)")))

    out.append("\n— Corsair (iCUE)")
    try:
        import cuesdk  # noqa: F401
        out.append(t("  pacchetto cuesdk: ok"))
        for did, name, n in CorsairBackend.get().names():
            out.append(t("  trovato: {name} ({n} LED)", name=name, n=n))
    except Exception as e:  # noqa: BLE001
        out.append(t("  errore: {e}", e=e))

    out.append("\n— OpenRGB")
    try:
        with socket.create_connection(("127.0.0.1", 6742), timeout=0.5):
            out.append(t("  server SDK: attivo"))
        import brands
        cli = brands._orgb_client("127.0.0.1")
        with brands._ORGB["lock"]:
            cli.update()
            for d in cli.devices:
                try:
                    mode = d.modes[d.active_mode].name
                    has_direct = any(m.name.lower() == "direct" for m in d.modes)
                except Exception:  # noqa: BLE001
                    mode, has_direct = "?", False
                zones = ", ".join(f"{z.name}={len(z.leds)}" for z in d.zones)
                out.append(t("  {dev}: modalità «{mode}» · Direct {state}", dev=d.name, mode=mode,
                             state=t("disponibile") if has_direct else t("NON disponibile")) + f" · zones: {zones}")
    except OSError:
        out.append(t("  server SDK: non attivo (facoltativo)"))
    except Exception as e:  # noqa: BLE001
        out.append(t("  errore lettura dispositivi: {e}", e=e))
    return "\n".join(out)


def diagnostics_ble(addresses, govee=()) -> str:
    import bluelights
    out = ""
    if addresses:
        out += "\n— Bluetooth (Lotus Lantern / ELK-BLEDOM)\n" + bluelights.diagnose(list(addresses))
    if govee:
        out += "\n— Govee (Bluetooth)\n" + bluelights.diagnose_govee(list(govee))
    return out
