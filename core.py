"""OpenAmbient - motore: cattura schermo, calcolo colori, controllo luci WiZ e Govee in LAN."""
from __future__ import annotations

from i18n import t
import base64
import colorsys
import json
import os
import socket
import threading
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np

import brands

WIZ_PORT = 38899
GOVEE_MCAST = ("239.255.255.250", 4001)
GOVEE_LISTEN_PORT = 4002
GOVEE_CMD_PORT = 4003

ZONES = ["intero", "sinistra", "destra", "alto", "basso", "centro"]
LAYOUTS = ["verticale", "orizzontale"]
CENTER_MODES = ["spenta", "canale freddo", "canale caldo", "due zone (ratio)"]


# --------------------------------------------------------------------------- config

@dataclass
class DeviceConfig:
    kind: str                      # "wiz" | "govee" | "hue" | "dirigera" | "nanoleaf" | "wled" | "lifx" | "yeelight" | "ha"
    ip: str
    name: str = ""
    token: str = ""                # hub: chiave ottenuta con l'abbinamento
    light_id: str = ""             # hub: id della lampada (WLED: numero di LED)
    url: str = ""                  # Home Assistant: indirizzo
    enabled: bool = True
    intensity: int = 80            # intensità massima 1-100
    min_intensity: int = 10        # intensità minima (scene scure)
    dark: str = "ultimo"           # schermo nero: "ultimo" colore, "bianco" tenue, "spenta"
    zone: str = "intero"           # zona dello schermo da cui prendere il colore
    dynamic_brightness: bool = True  # la luminosità segue quella dello schermo
    smoothing: float = 0.6         # 0 = istantaneo, 0.95 = molto morbido
    max_rate: float = 10.0         # aggiornamenti al secondo massimi
    segment_mode: bool = False     # solo Govee: colori diversi per segmento
    segments: int = 10
    segment_layout: str = "verticale"
    reverse: bool = False
    center_mode: str = "spenta"     # solo WiZ: come accendere la luce centrale della plafoniera
    center_level: int = 50          # intensità luce centrale 0-100
    pastel_white: bool = True       # solo WiZ: usa i LED bianchi per i colori chiari/pastello
    saturation: float = 1.0         # saturazione di questa luce (moltiplica quella generale)
    icon: str = ""                  # icona scelta dall'utente ("" = automatica in base al tipo)

    @property
    def uid(self) -> str:
        return f"{self.kind}:{self.url or self.ip}:{self.light_id}"


@dataclass
class AppConfig:
    monitor: int = 1
    fps: int = 30
    saturation: float = 1.0
    gamma: float = 2.0             # correzione colore LED (1.0 = nessuna)
    master: int = 100              # intensità generale 0-100 (moltiplica tutte le luci)
    black_threshold: int = 12      # sotto questa luminosità (0-255) lo schermo è "nero"
    profile: str = "Predefinito"
    profiles: dict = field(default_factory=dict)   # profili personalizzati
    mode: str = "schermo"          # "schermo" | "musica" | "statico"
    work_temp: int = 4500          # profilo Lavoro: temperatura in Kelvin
    work_bri: int = 90             # profilo Lavoro: intensità
    relax_temp: int = 2400         # profilo Relax
    relax_bri: int = 35
    static_temp: int = 4500        # luce fissa attuale (copiata da Lavoro o Relax)
    static_bri: int = 90
    work_govee: str = "bianche"    # barre con luce fissa: "bianche" | "spente"
    music_sens: float = 1.0        # profilo Musica: sensibilità
    music_speed: float = 1.0       # profilo Musica: velocità cambio colore
    music_beat: bool = True        # profilo Musica: lampo sui bassi
    music_palette: str = "Arcobaleno"   # profilo Musica: combinazione di colori
    perf: str = "Bilanciata"       # prestazioni: Leggera | Bilanciata | Massima
    lang: str = "auto"             # lingua interfaccia: auto | it | en
    devices: list = field(default_factory=list)

    def device_objs(self) -> list[DeviceConfig]:
        return self.devices


def app_dir() -> Path:
    """Cartella dell'app (o dell'.exe se impacchettata con PyInstaller)."""
    import sys
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def resource_path(name: str) -> str:
    import sys
    base = Path(getattr(sys, "_MEIPASS", app_dir()))
    return str(base / name)


def data_dir() -> Path:
    """Versione portable: se accanto all'app c'è il file «portable.txt», i dati restano nella sottocartella
    «data» (si porta tutto su chiavetta). Altrimenti vanno in %APPDATA%\\OpenAmbient."""
    if (app_dir() / "portable.txt").exists():
        p = app_dir() / "data"
    else:
        base = Path(os.environ.get("APPDATA") or str(Path.home()))
        p = base / "OpenAmbient"
        old = base / "AmbiScapePC"                       # migrazione dalle versioni precedenti
        if not p.exists() and (old / "config.json").exists():
            p.mkdir(parents=True, exist_ok=True)
            (p / "config.json").write_bytes((old / "config.json").read_bytes())
    p.mkdir(parents=True, exist_ok=True)
    return p


def config_path() -> Path:
    return data_dir() / "config.json"


def _protect(secret: str) -> str:
    """Cifra un token con Windows DPAPI (leggibile solo dal tuo utente Windows su questo PC)."""
    if not secret or secret.startswith("dpapi:"):
        return secret
    try:
        import win32crypt
        blob = win32crypt.CryptProtectData(secret.encode(), "OpenAmbient", None, None, None, 0)
        return "dpapi:" + base64.b64encode(blob).decode()
    except Exception:  # noqa: BLE001  (fuori da Windows resta in chiaro)
        return secret


def _unprotect(value: str) -> str:
    if not value or not value.startswith("dpapi:"):
        return value
    try:
        import win32crypt
        return win32crypt.CryptUnprotectData(base64.b64decode(value[6:]), None, None, None, 0)[1].decode()
    except Exception:  # noqa: BLE001
        return ""


def load_config() -> AppConfig:
    try:
        raw = json.loads(config_path().read_text(encoding="utf-8"))
        devs = [DeviceConfig(**{k: v for k, v in d.items() if k in DeviceConfig.__dataclass_fields__})
                for d in raw.pop("devices", [])]
        for d in devs:
            d.token = _unprotect(d.token)
        cfg = AppConfig(**{k: v for k, v in raw.items() if k in AppConfig.__dataclass_fields__})
        cfg.devices = devs
        return cfg
    except Exception:
        return AppConfig()


def save_config(cfg: AppConfig) -> None:
    data = asdict(cfg)
    for d in data.get("devices", []):
        d["token"] = _protect(d.get("token", ""))
    config_path().write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


# --------------------------------------------------------------------------- dispositivi

class WizLight:
    linear_output = True
    supports_segments = False
    segment_mode = False
    """Lampadine/plafoniere WiZ: JSON via UDP sulla porta 38899 (serve 'Allow local communication')."""

    def __init__(self, ip: str):
        self.ip = ip
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

    def _send(self, method: str, params: dict) -> None:
        msg = json.dumps({"id": 1, "method": method, "params": params}).encode()
        self.sock.sendto(msg, (self.ip, WIZ_PORT))

    def power(self, on: bool) -> None:
        self._send("setState", {"state": on})

    def set_color(self, rgb, brightness: float, extra: dict | None = None) -> None:
        r, g, b = (max(0, min(255, int(c))) for c in rgb)
        extra = {k: int(v) for k, v in (extra or {}).items() if v is not None}
        if r == g == b == 0 and not extra.get("c") and not extra.get("w"):
            r = g = b = 1
        dimming = int(max(10, min(100, round(brightness))))   # WiZ accetta 10-100
        self._send("setPilot", {"state": True, "r": r, "g": g, "b": b, "dimming": dimming, **extra})

    def set_white(self, kelvin: int, brightness: float) -> None:
        self._send("setPilot", {"state": True, "temp": int(max(2200, min(6500, kelvin))),
                                "dimming": int(max(10, min(100, brightness)))})

    def query(self, method: str, timeout: float = 1.0) -> dict | None:
        self.sock.settimeout(timeout)
        self._send(method, {})
        try:
            data, _ = self.sock.recvfrom(4096)
            return json.loads(data).get("result")
        except (OSError, ValueError):
            return None

    def start(self, cfg: DeviceConfig) -> None:
        self.power(True)

    def stop(self) -> None:
        pass

    def close(self) -> None:
        self.sock.close()


def _razer_packet(cmd: int, data: bytes) -> str:
    """Pacchetto binario del protocollo 'razer' Govee (controllo per LED), in base64."""
    n = len(data)
    pkt = bytes([0xBB, (n >> 8) & 0xFF, n & 0xFF, cmd]) + data
    xor = 0
    for byte in pkt:
        xor ^= byte
    return base64.b64encode(pkt + bytes([xor])).decode()


class GoveeLight:
    linear_output = True
    supports_segments = True
    """Dispositivi Govee con API LAN (attivare 'LAN Control' nell'app Govee Home)."""

    def __init__(self, ip: str):
        self.ip = ip
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.segment_mode = False
        self._last_keepalive = 0.0

    def _send(self, cmd: str, data: dict) -> None:
        msg = json.dumps({"msg": {"cmd": cmd, "data": data}}).encode()
        self.sock.sendto(msg, (self.ip, GOVEE_CMD_PORT))

    def power(self, on: bool) -> None:
        self._send("turn", {"value": 1 if on else 0})

    def set_brightness(self, value: int) -> None:
        self._send("brightness", {"value": int(max(1, min(100, value)))})

    def set_color(self, rgb, brightness: float, extra: dict | None = None) -> None:
        k = max(0.0, min(1.0, brightness / 100.0))
        r, g, b = (int(max(0, min(255, c * k))) for c in rgb)
        self._send("colorwc", {"color": {"r": r, "g": g, "b": b}, "colorTemInKelvin": 0})

    def set_white(self, kelvin: int, brightness: float) -> None:
        self.set_brightness(int(brightness))
        self._send("colorwc", {"color": {"r": 0, "g": 0, "b": 0},
                               "colorTemInKelvin": int(max(2000, min(9000, kelvin)))})

    def razer_enable(self, on: bool) -> None:
        self._send("razer", {"pt": _razer_packet(0xB1, bytes([1 if on else 0]))})

    def set_segments(self, colors, brightness: float) -> None:
        now = time.monotonic()
        if now - self._last_keepalive > 2.0:          # il dispositivo esce dalla modalità se non "richiamato"
            self.razer_enable(True)
            self._last_keepalive = now
        k = max(0.0, min(1.0, brightness / 100.0))
        body = bytearray([0x00, len(colors)])          # 0x00 = niente sfumatura interna
        for rgb in colors:
            body += bytes(int(max(0, min(255, c * k))) for c in rgb)
        self._send("razer", {"pt": _razer_packet(0xB0, bytes(body))})

    def start(self, cfg: DeviceConfig) -> None:
        self.power(True)
        self.set_brightness(100)        # l'intensità viene applicata scalando i colori
        self.segment_mode = cfg.segment_mode
        if self.segment_mode:
            self.razer_enable(True)
            self._last_keepalive = time.monotonic()

    def stop(self) -> None:
        if self.segment_mode:
            self.razer_enable(False)
            self.segment_mode = False

    def close(self) -> None:
        self.sock.close()


def make_device(cfg: DeviceConfig):
    if cfg.kind == "wiz":
        return WizLight(cfg.ip)
    if cfg.kind == "govee":
        return GoveeLight(cfg.ip)
    if cfg.kind in brands.PC_KINDS:
        import pcsdk
        return pcsdk.make(cfg)
    return brands.make(cfg)


# --------------------------------------------------------------------------- ricerca in rete

def _local_ip() -> str:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        return s.getsockname()[0]
    except Exception:
        return "0.0.0.0"
    finally:
        s.close()


def local_ipv4s() -> list[str]:
    """IP del PC su tutte le schede di rete (prima quella principale), esclusi loopback e link-local."""
    ips = [_local_ip()]
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ips.append(info[4][0])
    except OSError:
        pass
    out = []
    for ip in ips:
        if ip and ip not in out and not ip.startswith(("127.", "169.254.", "0.")):
            out.append(ip)
    return out[:4]


def _subnet_hosts(ip: str) -> list[str]:
    base = ip.rsplit(".", 1)[0]
    return [f"{base}.{i}" for i in range(1, 255) if f"{base}.{i}" != ip]


def _sweep(sockets_targets, payloads, timeout, parse):
    """Invia i pacchetti da ogni socket e raccoglie le risposte finché scade il tempo."""
    import select
    found = {}
    end = time.monotonic() + timeout
    rounds = 0
    socks = [s for s, _ in sockets_targets]
    while time.monotonic() < end:
        if rounds < 2:                                   # due giri di invio (UDP può perdere pacchetti)
            for s, targets in sockets_targets:
                for addr in targets:
                    for p in payloads:
                        try:
                            s.sendto(p, addr)
                        except OSError:
                            pass
            rounds += 1
        ready, _, _ = select.select(socks, [], [], 0.4)
        for s in ready:
            try:
                data, (ip, _) = s.recvfrom(4096)
            except OSError:
                continue
            item = parse(data, ip)
            if item:
                found[item["ip"]] = item
    return list(found.values())


def discover_wiz(timeout: float = 3.0) -> tuple[list[dict], list[str]]:
    """Broadcast + interrogazione diretta di ogni indirizzo della sottorete (porta 38899)."""
    local = local_ipv4s()
    st = []
    for ip in local:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        try:
            s.bind((ip, 0))
        except OSError:
            s.close()
            continue
        base = ip.rsplit(".", 1)[0]
        targets = [("255.255.255.255", WIZ_PORT), (f"{base}.255", WIZ_PORT)]
        targets += [(h, WIZ_PORT) for h in _subnet_hosts(ip)]
        st.append((s, targets))
    payload = json.dumps({"method": "getPilot", "params": {}}).encode()

    def parse(data, ip):
        try:
            j = json.loads(data)
        except Exception:
            return None
        if not isinstance(j, dict) or "result" not in j and "method" not in j:
            return None
        mac = (j.get("result") or {}).get("mac", "") if isinstance(j.get("result"), dict) else ""
        return {"kind": "wiz", "ip": ip, "name": f"WiZ {mac[-4:].upper()}" if mac else "WiZ"}

    try:
        return _sweep(st, [payload], timeout, parse), local
    finally:
        for s, _ in st:
            s.close()


def discover_govee(timeout: float = 3.0) -> tuple[list[dict], str | None]:
    """Multicast su ogni scheda di rete + richiesta diretta agli indirizzi della sottorete.
    Ritorna (dispositivi, errore). La porta 4002 può essere occupata da Govee Desktop."""
    local = local_ipv4s()
    try:
        rx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        rx.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        rx.bind(("", GOVEE_LISTEN_PORT))
    except OSError:
        return [], t("Porta 4002 occupata: chiudi Govee Desktop (anche dalla barra delle icone) e riprova.")
    for ip in local:
        try:
            mreq = socket.inet_aton(GOVEE_MCAST[0]) + socket.inet_aton(ip)
            rx.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, mreq)
        except OSError:
            pass
    txs = []
    for ip in local:
        tx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            tx.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 2)
            tx.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(ip))
            tx.bind((ip, 0))
        except OSError:
            tx.close()
            continue
        txs.append(tx)
    msg = json.dumps({"msg": {"cmd": "scan", "data": {"account_topic": "reserve"}}}).encode()
    end = time.monotonic() + timeout
    found = {}
    import select
    try:
        for rnd in range(2):
            for tx, ip in zip(txs, local):
                targets = [GOVEE_MCAST] + [(h, GOVEE_MCAST[1]) for h in _subnet_hosts(ip)]
                for addr in targets:
                    try:
                        tx.sendto(msg, addr)
                    except OSError:
                        pass
            if rnd == 0:
                time.sleep(0.3)
        while time.monotonic() < end:
            ready, _, _ = select.select([rx], [], [], 0.4)
            if not ready:
                continue
            data, (ip, _) = rx.recvfrom(4096)
            try:
                d = json.loads(data)["msg"]["data"]
                if "ip" not in d and "sku" not in d:
                    continue
                found[d.get("ip", ip)] = {"kind": "govee", "ip": d.get("ip", ip),
                                         "name": f"Govee {d.get('sku', '')}".strip()}
            except Exception:
                pass
    finally:
        rx.close()
        for tx in txs:
            tx.close()
    return list(found.values()), None


# --------------------------------------------------------------------------- calcolo colori

def zone_slice(frame: np.ndarray, zone: str) -> np.ndarray:
    h, w = frame.shape[:2]
    if zone == "sinistra":
        return frame[:, : max(1, w // 4)]
    if zone == "destra":
        return frame[:, w - max(1, w // 4):]
    if zone == "alto":
        return frame[: max(1, h // 4)]
    if zone == "basso":
        return frame[h - max(1, h // 4):]
    if zone == "centro":
        return frame[h // 4: h - h // 4 or h, w // 4: w - w // 4 or w]
    return frame


def region_color(region: np.ndarray) -> tuple[np.ndarray, float]:
    """Colore rappresentativo (privilegia i pixel saturi e luminosi) + luminosità media 0-1."""
    px = region.reshape(-1, 3).astype(np.float32)
    if px.size == 0:
        return np.zeros(3, np.float32), 0.0
    mx = px.max(axis=1)
    mn = px.min(axis=1)
    sat = (mx - mn) / (mx + 1e-6)
    weight = 0.05 + sat * (mx / 255.0) ** 2
    color = (px * weight[:, None]).sum(axis=0) / weight.sum()
    return color, float(mx.mean() / 255.0)


def vivid(color: np.ndarray, saturation: float) -> tuple[float, float, float]:
    """Aumenta la saturazione e porta il colore a piena luminosità (l'intensità è gestita a parte)."""
    r, g, b = (float(c) / 255.0 for c in color)
    h, s, v = colorsys.rgb_to_hsv(r, g, b)
    if v < 1e-4:
        return (255.0, 255.0, 255.0)
    s = min(1.0, s * saturation)
    r, g, b = colorsys.hsv_to_rgb(h, s, 1.0)
    return (r * 255.0, g * 255.0, b * 255.0)


def led_correct(rgb, gamma: float) -> np.ndarray:
    """Gli schermi lavorano in sRGB, i LED sono lineari: senza correzione i colori misti
    (arancio, rosa, viola...) sui LED risultano slavati o con la tinta spostata."""
    c = np.clip(np.asarray(rgb, dtype=np.float32) / 255.0, 0, 1)
    return (c ** max(0.5, gamma)) * 255.0


def wiz_output(rgb_led, dev: "DeviceConfig"):
    """Da RGB (già corretto) a parametri WiZ: bianco per i pastello + luce centrale."""
    r, g, b = (float(x) for x in rgb_led)
    extra = {}
    white = 0.0
    if dev.pastel_white:
        white = min(r, g, b)
        r, g, b = r - white, g - white, b - white
    lvl = max(0, min(100, dev.center_level))
    if dev.center_mode == "canale freddo":
        extra["c"] = max(white, lvl * 2.55)
    elif dev.center_mode == "canale caldo":
        extra["w"] = lvl * 2.55
        if white:
            extra["c"] = white
    else:
        if dev.center_mode == "due zone (ratio)":
            extra["ratio"] = lvl
        if white:
            extra["c"] = white
    return (r, g, b), extra


def target_brightness(dev: DeviceConfig, level: float, black: bool, master: int) -> float:
    lo, hi = sorted((dev.min_intensity, dev.intensity))
    if not dev.dynamic_brightness:
        bri = hi
    elif black:
        bri = lo
    else:
        f = min(1.0, level / 0.55) ** 0.8          # scene a metà luminosità = intensità piena
        bri = lo + (hi - lo) * f
    return bri * master / 100.0


def zone_rect(h: int, w: int, zone: str) -> tuple[int, int, int, int]:
    """Rettangolo (y0, y1, x0, x1) della zona dello schermo (stessi confini di zone_slice)."""
    qh, qw = max(1, h // 4), max(1, w // 4)
    return {"sinistra": (0, h, 0, qw), "destra": (0, h, w - qw, w), "alto": (0, qh, 0, w),
            "basso": (h - qh, h, 0, w), "centro": (h // 4, h - h // 4 or h, w // 4, w - w // 4 or w)
            }.get(zone, (0, h, 0, w))


def segment_rects(rect, n: int, layout: str, reverse: bool):
    y0, y1, x0, x1 = rect
    n = max(1, n)
    def cuts(a, b):                      # stessi confini di numpy.array_split
        q, r = divmod(b - a, n)
        pos = [a]
        for i in range(n):
            pos.append(pos[-1] + q + (1 if i < r else 0))
        return pos

    if layout == "verticale":
        c = cuts(y0, y1)
        out = [(c[i], max(c[i + 1], c[i] + 1), x0, x1) for i in range(n)]
    else:
        c = cuts(x0, x1)
        out = [(y0, y1, c[i], max(c[i + 1], c[i] + 1)) for i in range(n)]
    return out[::-1] if reverse else out


class FrameStats:
    """Somme cumulative del fotogramma: il colore di qualsiasi zona rettangolare si calcola con 4 letture,
    qualunque sia la sua grandezza e il numero di luci/zone."""

    def __init__(self, frame: np.ndarray):
        px = frame.astype(np.float32)
        mx = px.max(axis=2)
        mn = px.min(axis=2)
        sat = (mx - mn) / (mx + 1e-6)
        wgt = 0.05 + sat * (mx / 255.0) ** 2
        self.h, self.w = mx.shape
        self.iw = self._integral(wgt)
        self.ic = self._integral(px * wgt[..., None])
        self.im = self._integral(mx)

    @staticmethod
    def _integral(a):
        out = np.zeros((a.shape[0] + 1, a.shape[1] + 1) + a.shape[2:], dtype=np.float64)
        out[1:, 1:] = a.cumsum(0).cumsum(1)
        return out

    @staticmethod
    def _sum(ii, y0, y1, x0, x1):
        return ii[y1, x1] - ii[y0, x1] - ii[y1, x0] + ii[y0, x0]

    def color(self, rect):
        y0, y1, x0, x1 = (int(v) for v in rect)
        y1, x1 = max(y1, y0 + 1), max(x1, x0 + 1)
        wsum = self._sum(self.iw, y0, y1, x0, x1)
        c = self._sum(self.ic, y0, y1, x0, x1) / max(wsum, 1e-9)
        level = self._sum(self.im, y0, y1, x0, x1) / ((y1 - y0) * (x1 - x0)) / 255.0
        return c.astype(np.float32), float(level)


def segment_regions(region: np.ndarray, n: int, layout: str, reverse: bool) -> list[np.ndarray]:
    n = max(1, n)
    axis = 0 if layout == "verticale" else 1
    parts = np.array_split(region, n, axis=axis)
    return parts[::-1] if reverse else parts


# --------------------------------------------------------------------------- motore

class _DevState:
    def __init__(self, cfg: DeviceConfig):
        self.cfg = cfg
        self.dev = make_device(cfg)
        self.rgb = None
        self.bri = None
        self.segs = None
        self.last_send = 0.0
        self.sent_rgb = None
        self.sent_bri = None
        self.error = None
        self.lit_rgb = None      # ultimo colore "vero" (schermo non nero)
        self.lit_segs = None


DARK_MODES = {"ultimo": "Ultimo colore", "bianco": "Bianco tenue", "spenta": "Spenta"}
DARK_WHITE = (255, 190, 130)     # bianco caldo per le scene nere


def dark_rgb(st, n=None):
    """Colore da usare quando la zona dello schermo è nera (invece di spegnere la luce)."""
    mode = st.cfg.dark
    if mode == "spenta":
        return None
    if mode == "ultimo" and st.lit_rgb is not None:
        return st.lit_rgb
    return np.array(DARK_WHITE, dtype=np.float32)


# icone disponibili nelle schede (file in icons/<nome>.png)
ICONS = {"lampadina": "Lampadina", "plafoniera": "Plafoniera", "terra": "Lampada da terra",
         "tavolo": "Lampada da tavolo", "bar": "Barra luminosa", "strisce": "Striscia LED", "ventola": "Ventola",
         "ram": "RAM", "mouse": "Mouse", "tastiera": "Tastiera", "gpu": "Scheda video", "cpu": "CPU / scheda madre"}


def default_icon(d: "DeviceConfig") -> str:
    if d.icon in ICONS:
        return d.icon
    name = (d.name or "").lower()
    for key, icon in (("plafon", "plafoniera"), ("ventol", "ventola"), ("fan", "ventola"), ("strimer", "strisce"),
                      ("strip", "strisce"), ("ram", "ram"), ("dominator", "ram"), ("vengeance", "ram"),
                      ("mouse", "mouse"), ("naga", "mouse"), ("tastier", "tastiera"), ("keyboard", "tastiera"),
                      ("gpu", "gpu"), ("rtx", "gpu"), ("geforce", "gpu"), ("radeon", "gpu"), ("logo", "cpu"),
                      ("x870", "cpu"), ("mainboard", "cpu"), ("bar", "bar")):
        if key in name:
            return icon
    return {"govee": "bar", "wled": "strisce", "openrgb": "strisce", "asus": "cpu", "razer": "mouse",
            "logitech": "tastiera", "corsair": "ram", "nanoleaf": "strisce"}.get(d.kind, "lampadina")


# combinazioni di colori del profilo Musica (None = arcobaleno continuo)
MUSIC_PALETTES = {
    "Arcobaleno": None,
    "Rave": [(255, 0, 170), (0, 240, 255), (120, 255, 0), (150, 0, 255), (255, 255, 255)],
    "Concerto": [(255, 20, 0), (255, 150, 0), (255, 235, 200), (0, 60, 255), (200, 0, 60)],
    "Party": [(255, 60, 150), (255, 140, 0), (255, 230, 0), (0, 220, 200), (160, 60, 255)],
    "Christmas": [(255, 0, 0), (0, 200, 40), (255, 190, 40), (255, 255, 255)],
}


def palette_color(name: str, pos: float):
    """Colore della palette alla posizione pos (1.0 = un colore), con passaggio morbido tra i colori."""
    pal = MUSIC_PALETTES.get(name)
    if not pal:
        r, g, b = colorsys.hsv_to_rgb(pos % 1.0, 1.0, 1.0)
        return np.array((r * 255, g * 255, b * 255), dtype=np.float32)
    n = len(pal)
    i = int(np.floor(pos)) % n
    f = pos - np.floor(pos)
    f = min(1.0, max(0.0, (f - 0.6) / 0.4))              # colore pieno per il 60% del tempo, poi passaggio
    f = f * f * (3 - 2 * f)                              # breve e morbido (niente colori "sporchi" a lungo)
    a, b = np.array(pal[i], np.float32), np.array(pal[(i + 1) % n], np.float32)
    return a * (1 - f) + b * f


# prestazioni: fps massimi, larghezza dell'immagine analizzata, fps quando lo schermo è fermo
PERF = {"Leggera": (15, 96, 4), "Bilanciata": (30, 160, 8), "Massima": (60, 256, 30)}


class AudioSource:
    """Audio in uscita dal PC (quello che senti) tramite loopback WASAPI su Windows."""

    def __init__(self):
        self.rate = 48000
        self.channels = 2
        self._pa = self._stream = self._rec = None
        try:
            import pyaudiowpatch as pyaudio
            pa = pyaudio.PyAudio()
            wasapi = pa.get_host_api_info_by_type(pyaudio.paWASAPI)
            spk = pa.get_device_info_by_index(wasapi["defaultOutputDevice"])
            if not spk.get("isLoopbackDevice"):
                for lb in pa.get_loopback_device_info_generator():
                    if spk["name"] in lb["name"]:
                        spk = lb
                        break
            self.rate = int(spk["defaultSampleRate"])
            self.channels = max(1, int(spk["maxInputChannels"]))
            self._stream = pa.open(format=pyaudio.paInt16, channels=self.channels, rate=self.rate,
                                   input=True, input_device_index=spk["index"], frames_per_buffer=1024)
            self._pa = pa
            return
        except ImportError:
            pass
        import soundcard as sc   # alternativa
        mic = sc.get_microphone(id=str(sc.default_speaker().name), include_loopback=True)
        self._rec = mic.recorder(samplerate=self.rate, blocksize=1024)
        self._rec.__enter__()

    def read(self, n: int = 1024) -> np.ndarray:
        if self._stream is not None:
            raw = self._stream.read(n, exception_on_overflow=False)
            data = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
            return data.reshape(-1, self.channels).mean(axis=1)
        return self._rec.record(numframes=n).mean(axis=1)

    def close(self):
        try:
            if self._stream is not None:
                self._stream.stop_stream()
                self._stream.close()
                self._pa.terminate()
            if self._rec is not None:
                self._rec.__exit__(None, None, None)
        except Exception:  # noqa: BLE001
            pass


class MusicAnalyzer:
    """Trasforma l'audio in colore + livello: volume con guadagno automatico, colpi di basso, colore che ruota."""

    def __init__(self, rate: int):
        self.rate = rate
        self.peak = 1e-3
        self.bass_avg = 0.0
        self.hue = 0.0
        self.pulse = 0.0
        self.last_beat = 0.0
        self.t = time.monotonic()

    def feed(self, samples: np.ndarray, sens: float, speed: float, beat_on: bool):
        now = time.monotonic()
        dt, self.t = now - self.t, now
        rms = float(np.sqrt(np.mean(samples ** 2))) if samples.size else 0.0
        spec = np.abs(np.fft.rfft(samples * np.hanning(len(samples)))) if samples.size else np.zeros(1)
        freqs = np.fft.rfftfreq(len(samples), 1.0 / self.rate) if samples.size else np.zeros(1)
        bass = float(spec[(freqs >= 30) & (freqs < 150)].mean()) if samples.size else 0.0
        self.peak = max(self.peak * 0.997, rms, 1e-4)
        level = min(1.0, (rms / self.peak) * sens) if rms > 2e-4 else 0.0
        beat = False
        if self.bass_avg > 0 and bass > self.bass_avg * (1.6 / max(0.3, sens)) and now - self.last_beat > 0.18 \
                and rms > 2e-3:
            beat = True
            self.last_beat = now
        self.bass_avg = bass if self.bass_avg == 0 else self.bass_avg * 0.92 + bass * 0.08
        self.hue = (self.hue + dt * 0.04 * speed + (0.13 if beat else 0.0)) % 1.0
        # nelle palette: scorre piano tra i colori e salta al successivo su ogni colpo di basso
        self.pos = getattr(self, "pos", 0.0) + dt * 0.25 * speed + (1.0 if beat else 0.0)
        self.pulse = 1.0 if (beat and beat_on) else self.pulse * 0.82
        out_level = max(level * 0.75, self.pulse) if rms > 2e-4 else 0.0
        r, g, b = colorsys.hsv_to_rgb(self.hue, 1.0, 1.0)
        return np.array((r * 255, g * 255, b * 255), dtype=np.float32), out_level, beat


class SyncEngine:
    def __init__(self, cfg: AppConfig):
        self.cfg = cfg
        self._thread = None
        self._stop = threading.Event()
        self.preview: dict[int, tuple] = {}   # id(DeviceConfig) -> (sorgente, luce, intensità)
        self.status = t("Fermo")
        self.measured_fps = 0.0

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> None:
        if self.running:
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=3)
        self._thread = None

    def _run(self) -> None:
        states, self.failed = [], []
        for d in self.cfg.devices:
            if not d.enabled:
                continue
            try:
                states.append(_DevState(d))
            except Exception as e:  # noqa: BLE001  (es. Synapse/G HUB chiusi): le altre luci continuano
                self.failed.append(f"{d.name or d.kind}: {e}")
        for st in states:
            try:
                st.dev.start(st.cfg)
            except Exception as e:  # noqa: BLE001
                st.error = str(e)
        try:
            if self.cfg.mode == "musica":
                self._run_music(states)
            else:
                self._run_screen(states)
        except Exception as e:  # noqa: BLE001
            self.status = t("Errore: {e}", e=e)
        finally:
            for st in states:
                try:
                    st.dev.stop()
                    st.dev.close()
                except Exception:  # noqa: BLE001
                    pass
            if not self.status.startswith((t("Errore"), "Errore")):
                self.status = t("Fermo")

    def _tick_fps(self, t0):
        self._frames = getattr(self, "_frames", 0) + 1
        self._t_fps = getattr(self, "_t_fps", t0)
        if t0 - self._t_fps >= 1.0:
            self.measured_fps = self._frames / (t0 - self._t_fps)
            self._frames, self._t_fps = 0, t0

    def _run_screen(self, states):
        try:
            import mss
        except ImportError:
            self.status = t("Errore: manca il pacchetto 'mss' (pip install mss)")
            return
        self.status = t("Schermo")
        last_sig, still_since = None, time.monotonic()
        with mss.mss() as sct:
            while not self._stop.is_set():
                t0 = time.monotonic()
                cap_fps, width, idle_fps = PERF.get(self.cfg.perf, PERF["Bilanciata"])
                mons = sct.monitors
                mon = mons[self.cfg.monitor] if 0 < self.cfg.monitor < len(mons) else mons[1 if len(mons) > 1 else 0]
                shot = sct.grab(mon)
                raw = np.frombuffer(shot.bgra, dtype=np.uint8).reshape(shot.height, shot.width, 4)
                step = max(1, shot.width // width)
                frame = raw[::step, ::step, 2::-1]                    # BGRA -> RGB, ridotto
                # schermo fermo (desktop, pausa, film in pausa): si rallenta per risparmiare CPU
                sig = frame[::8, ::8].astype(np.int16)
                if last_sig is None or sig.shape != last_sig.shape or np.abs(sig - last_sig).mean() > 1.5:
                    still_since = t0
                last_sig = sig
                idle = (t0 - still_since) > 2.0
                self._process(frame, states)
                self._tick_fps(t0)
                fps = idle_fps if idle else min(self.cfg.fps, cap_fps)
                self.idle = idle
                delay = 1.0 / max(1, fps) - (time.monotonic() - t0)
                if delay > 0:
                    self._stop.wait(delay)

    def _run_music(self, states, source=None):
        try:
            src = source or AudioSource()
        except Exception as e:  # noqa: BLE001
            self.status = t("Errore: audio non disponibile ({e})", e=e)
            return
        self.status = t("Musica")
        ana = MusicAnalyzer(src.rate)
        try:
            while not self._stop.is_set():
                t0 = time.monotonic()
                samples = src.read(1024)
                color, level, _ = ana.feed(samples, self.cfg.music_sens, self.cfg.music_speed, self.cfg.music_beat)
                self._process_music(states, color, level, ana.pos)
                self._tick_fps(t0)
        finally:
            src.close()

    # ------------------------------------------------------------------ invio
    def _apply(self, st, rgb_t, bri_t, seg_t, now, source_rgb):
        cfg, d = self.cfg, st.cfg
        a = max(0.0, min(0.97, d.smoothing))
        st.bri = bri_t if st.bri is None else st.bri * a + bri_t * (1 - a)
        if seg_t is not None and st.dev.supports_segments and st.dev.segment_mode:
            st.segs = seg_t if st.segs is None or st.segs.shape != seg_t.shape else st.segs * a + seg_t * (1 - a)
            st.rgb = st.segs.mean(axis=0)
            if now - st.last_send >= 1.0 / max(1.0, d.max_rate):
                segs = led_correct(st.segs, cfg.gamma) if st.dev.linear_output else st.segs
                self._safe(st, lambda: st.dev.set_segments(segs, st.bri))
                st.last_send = now
        else:
            st.rgb = rgb_t if st.rgb is None else st.rgb * a + rgb_t * (1 - a)
            due = now - st.last_send >= 1.0 / max(1.0, d.max_rate)
            changed = (st.sent_rgb is None or np.abs(st.rgb - st.sent_rgb).max() > 3
                       or abs(st.bri - st.sent_bri) > 1)
            if due and (changed or now - st.last_send > 2.0):
                led = led_correct(st.rgb, cfg.gamma) if st.dev.linear_output else st.rgb
                if isinstance(st.dev, WizLight):
                    out, extra = wiz_output(led, d)
                    self._safe(st, lambda: st.dev.set_color(out, st.bri, extra))
                else:
                    self._safe(st, lambda: st.dev.set_color(led, st.bri))
                st.last_send, st.sent_rgb, st.sent_bri = now, st.rgb.copy(), st.bri
        self.preview[id(d)] = (tuple(int(c) for c in source_rgb), tuple(int(c) for c in st.rgb), st.bri)

    def _process(self, frame: np.ndarray, states: list[_DevState]) -> None:
        cfg = self.cfg
        now = time.monotonic()
        thr = cfg.black_threshold / 255.0
        fs = FrameStats(frame)
        for st in states:
            d = st.cfg
            if not d.enabled:
                continue
            rect = zone_rect(fs.h, fs.w, d.zone)
            color, level = fs.color(rect)
            black = level < thr
            bri_t = target_brightness(d, level, black, cfg.master)
            fallback = dark_rgb(st) if black else None
            if black and fallback is None:
                bri_t = 0.0                                   # scelta "Spenta"
            seg_t = None
            if st.dev.supports_segments and st.dev.segment_mode:
                parts = []
                rects = segment_rects(rect, d.segments, d.segment_layout, d.reverse)
                prev = st.lit_segs if st.lit_segs is not None and len(st.lit_segs) == len(rects) else None
                for k, r in enumerate(rects):
                    c, lv = fs.color(r)
                    if lv >= thr:
                        parts.append(vivid(c, cfg.saturation * d.saturation))
                    elif d.dark == "spenta":
                        parts.append((0, 0, 0))
                    elif d.dark == "ultimo" and prev is not None:
                        parts.append(tuple(prev[k]))
                    else:
                        parts.append(tuple(fallback if fallback is not None else DARK_WHITE))
                seg_t = np.array(parts, dtype=np.float32)
                st.lit_segs = seg_t.copy()
            if black:
                rgb_t = fallback if fallback is not None else np.zeros(3, dtype=np.float32)
            else:
                rgb_t = np.array(vivid(color, cfg.saturation * d.saturation), dtype=np.float32)
                st.lit_rgb = rgb_t.copy()
            self._apply(st, rgb_t, bri_t, seg_t, now, color)

    def _process_music(self, states, color, level, pos=None) -> None:
        cfg = self.cfg
        now = time.monotonic()
        pal = cfg.music_palette if MUSIC_PALETTES.get(cfg.music_palette) else None
        h0 = colorsys.rgb_to_hsv(*(color / 255.0))[0]
        base = pos if (pal and pos is not None) else h0
        step = 0.5 if pal else 0.08          # sfasamento tra le luci: colore diverso per ognuna
        for i, st in enumerate(states):
            d = st.cfg
            if not d.enabled:
                continue
            lo, hi = sorted((d.min_intensity, d.intensity))
            bri_t = (lo + (hi - lo) * level if d.dynamic_brightness else hi) * cfg.master / 100.0
            rgb_t = palette_color(pal or "", base + i * step)
            seg_t = None
            if st.dev.supports_segments and st.dev.segment_mode:
                n = max(1, d.segments)
                spread = 1.0 if pal else 0.5
                seg_t = np.array([palette_color(pal or "", base + i * step + k * spread / n) for k in range(n)],
                                 dtype=np.float32)
            self._apply(st, rgb_t, bri_t, seg_t, now, rgb_t * max(0.15, level))

    @staticmethod
    def _safe(st: _DevState, fn) -> None:
        try:
            fn()
            st.error = None
        except Exception as e:  # noqa: BLE001
            st.error = str(e)


def test_device(cfg: DeviceConfig) -> str:
    """Lampeggia rosso, verde, blu per riconoscere la luce. Ritorna un breve esito."""
    dev = make_device(cfg)
    try:
        dev.power(True)
        if isinstance(dev, GoveeLight):
            dev.set_brightness(100)
        for rgb in ((255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 255, 255)):
            dev.set_color(rgb, max(60, cfg.intensity))
            time.sleep(0.6)
        return dev.info() if hasattr(dev, "info") else ""
    finally:
        dev.close()


# --------------------------------------------------------------------------- luce fissa (Lavoro / Relax)

def static_light(cfg: AppConfig, kelvin: int | None = None, bri: int | None = None) -> None:
    """Luce bianca normale da stanza su tutte le luci attive."""
    kelvin = kelvin or cfg.static_temp
    bri = bri or cfg.static_bri
    for d in cfg.devices:
        if not d.enabled:
            continue
        dev = make_device(d)
        try:
            if isinstance(dev, GoveeLight) and cfg.work_govee == "spente":
                dev.power(False)
                continue
            dev.power(True)
            if hasattr(dev, "razer_enable"):
                dev.razer_enable(False)
            dev.set_white(kelvin, bri * cfg.master / 100 if cfg.master else bri)
        except Exception:  # noqa: BLE001
            pass
        finally:
            dev.close()


def work_light(cfg: AppConfig) -> None:
    static_light(cfg, cfg.work_temp, cfg.work_bri)


# --------------------------------------------------------------------------- luce centrale WiZ

CENTER_TESTS = [
    ("Prova 1/4 · solo anello (rosso)", {}),
    ("Prova 2/4 · canale freddo", {"c": 255}),
    ("Prova 3/4 · canale caldo", {"w": 255}),
    ("Prova 4/4 · due zone (ratio)", {"ratio": 50}),
]


def wiz_model(ip: str) -> str:
    dev = WizLight(ip)
    try:
        res = dev.query("getSystemConfig") or {}
        return res.get("moduleName", "") or t("sconosciuto")
    finally:
        dev.close()


def test_center(cfg: DeviceConfig, report) -> None:
    """Accende anello rosso + un metodo alla volta per capire cosa accende la luce centrale."""
    report(t("Modello plafoniera: {model} · guarda quando si accende la luce centrale…", model=wiz_model(cfg.ip)))
    time.sleep(1.5)
    dev = WizLight(cfg.ip)
    try:
        for label, extra in CENTER_TESTS:
            report(t(label))
            dev.set_color((255, 0, 0), 100, extra)
            time.sleep(3)
        report(t("Fatto: scegli in «Luce centrale» il metodo con cui si è accesa (2, 3 o 4)."))
    finally:
        dev.close()


# --------------------------------------------------------------------------- profili

GLOBAL_KEYS = ["mode", "master", "saturation", "gamma", "fps", "black_threshold",
               "static_temp", "static_bri", "music_sens", "music_speed", "music_beat", "music_palette"]
DEVICE_KEYS = ["enabled", "intensity", "min_intensity", "zone", "dynamic_brightness", "smoothing",
               "max_rate", "segment_mode", "segments", "segment_layout", "reverse",
               "center_mode", "center_level", "pastel_white", "saturation", "icon", "dark"]

# profili pronti: un clic applica le regolazioni ideali per l'uso e avvia la modalità giusta
BUILTIN_PROFILES = {
    "Cinema": {
        "icon": "🎬", "desc": "Film e serie: transizioni morbide, luce più bassa, neri profondi.",
        "global": {"mode": "schermo", "master": 75, "saturation": 1.0, "gamma": 2.2, "fps": 30, "black_threshold": 14},
        "wiz": {"intensity": 45, "min_intensity": 5, "smoothing": 0.85, "max_rate": 8, "dynamic_brightness": True},
        "govee": {"intensity": 85, "min_intensity": 3, "smoothing": 0.45, "max_rate": 25, "dynamic_brightness": True},
    },
    "Gaming": {
        "icon": "🎮", "desc": "Giochi: reazione rapida, colori vivi, luce piena.",
        "global": {"mode": "schermo", "master": 100, "saturation": 1.25, "gamma": 2.0, "fps": 50, "black_threshold": 10},
        "wiz": {"intensity": 70, "min_intensity": 10, "smoothing": 0.55, "max_rate": 12, "dynamic_brightness": True},
        "govee": {"intensity": 100, "min_intensity": 5, "smoothing": 0.2, "max_rate": 30, "dynamic_brightness": True},
    },
    "Musica": {
        "icon": "🎵", "desc": "Le luci seguono l'audio del PC: pulsano sui bassi e cambiano colore.",
        "global": {"mode": "musica", "master": 100, "gamma": 2.0},
        "wiz": {"intensity": 80, "min_intensity": 10, "smoothing": 0.35, "max_rate": 12, "dynamic_brightness": True},
        "govee": {"intensity": 100, "min_intensity": 5, "smoothing": 0.1, "max_rate": 30, "dynamic_brightness": True},
    },
    "Lavoro": {
        "icon": "💼", "desc": "Produttività: luce bianca neutra e uniforme, niente effetti.",
        "global": {"mode": "statico"}, "static": ("work_temp", "work_bri"),
    },
    "Relax": {
        "icon": "🌙", "desc": "Luce calda e bassa per rilassarsi.",
        "global": {"mode": "statico"}, "static": ("relax_temp", "relax_bri"),
    },
}
DEFAULT_PROFILE = "Gaming"


def profile_names(cfg: AppConfig) -> list[str]:
    return list(BUILTIN_PROFILES) + [n for n in cfg.profiles if n not in BUILTIN_PROFILES]


def custom_profile_names(cfg: AppConfig) -> list[str]:
    return [n for n in cfg.profiles if n not in BUILTIN_PROFILES]


def snapshot_profile(cfg: AppConfig) -> dict:
    return {"global": {k: getattr(cfg, k) for k in GLOBAL_KEYS},
            "devices": {d.uid: {k: getattr(d, k) for k in DEVICE_KEYS} for d in cfg.devices}}


def apply_profile(cfg: AppConfig, name: str) -> None:
    if name in BUILTIN_PROFILES:
        p = BUILTIN_PROFILES[name]
        for k, v in p["global"].items():
            setattr(cfg, k, v)
        if "static" in p:
            tk, bk = p["static"]
            cfg.static_temp, cfg.static_bri = getattr(cfg, tk), getattr(cfg, bk)
        else:
            for d in cfg.devices:
                for k, v in kind_settings(name, d.kind).items():
                    setattr(d, k, v)
    elif name in cfg.profiles:
        p = cfg.profiles[name]
        for k, v in p.get("global", {}).items():
            if k in GLOBAL_KEYS:
                setattr(cfg, k, v)
        saved = p.get("devices", {})
        for d in cfg.devices:
            for k, v in saved.get(d.uid, saved.get(d.ip, {})).items():
                if k in DEVICE_KEYS:
                    setattr(d, k, v)
    cfg.profile = name


# limiti di velocità per tipo (hub Zigbee e Home Assistant sono lenti, LED diretti veloci)
MAX_RATE = {"wiz": 15, "govee": 30, "wled": 40, "lifx": 20, "yeelight": 15,
            "hue": 5, "nanoleaf": 5, "ha": 4, "dirigera": 3, "openrgb": 30,
            "asus": 30, "razer": 20, "logitech": 30, "corsair": 30}
FAST_KINDS = {"govee", "wled", "lifx", "openrgb", "asus", "razer", "logitech", "corsair"}


def kind_settings(profile: str, kind: str) -> dict:
    """Regolazioni di un profilo pronto per un tipo di luce."""
    p = BUILTIN_PROFILES.get(profile)
    if not p or "wiz" not in p:
        p = BUILTIN_PROFILES[DEFAULT_PROFILE]
    base = dict(p.get(kind) or p["govee" if kind in FAST_KINDS else "wiz"])
    base["max_rate"] = min(base.get("max_rate", 10), MAX_RATE.get(kind, 10))
    return base
