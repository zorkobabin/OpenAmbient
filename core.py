"""OpenAmbient - motore: cattura schermo, calcolo colori, controllo luci WiZ e Govee in LAN."""
from __future__ import annotations

from i18n import t
import base64
import colorsys
import json
import os
import socket
import sys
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

ZONES = ["intero", "sinistra", "destra", "alto", "basso", "centro",
         "bordo sinistro", "bordo destro", "bordo alto", "bordo basso"]
EDGE = 0.12                       # spessore delle zone "bordo" (12% dello schermo)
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
    ble_color: str = ""            # solo Govee Bluetooth: variante del comando colore ("" auto, "02", "0d", "1501")
    segments: int = 10
    segment_layout: str = "verticale"
    reverse: bool = False
    center_mode: str = "spenta"     # solo WiZ: come accendere la luce centrale della plafoniera
    center_level: int = 50          # intensità luce centrale 0-100
    pastel_white: bool = True       # solo WiZ: usa i LED bianchi per i colori chiari/pastello
    saturation: float = 1.0         # saturazione di questa luce (moltiplica quella generale)
    icon: str = ""                  # icona scelta dall'utente ("" = automatica in base al tipo)
    wb_r: int = 100                 # bilanciamento colore dei LED di questa luce (guadagno % per canale)
    wb_g: int = 100
    wb_b: int = 100
    map_x: float = -1.0             # posizione sulla mappa della stanza (0-1; -1 = automatica dalla zona)
    map_y: float = -1.0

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
    color_method: str = "dominante"  # "dominante" = colore prevalente della zona, "media" = media pesata
    openrgb_path: str = ""         # percorso di OpenRGB (se non è nella cartella standard)
    openrgb_launch: bool = False   # apri OpenRGB insieme a OpenAmbient se non è già aperto
    off_shutdown: bool = True      # spegni le luci in dissolvenza quando si spegne il PC
    off_sleep: bool = True         # … quando il PC va in standby (si riaccendono al risveglio)
    off_lock: bool = False         # … quando si blocca il PC (Win+L)
    off_display: bool = False      # … quando lo schermo si spegne da solo
    fade_s: float = 2.0            # durata della dissolvenza allo spegnimento del PC (secondi)
    close_to_tray: bool = True     # Windows: la X nasconde la finestra, OpenAmbient resta vicino all'orologio
    tray_hint_shown: bool = False
    check_updates: bool = True     # all'avvio controlla se su GitHub c'è una versione nuova (solo avviso)
    skip_version: str = ""         # versione per cui l'utente ha scelto «Ignora»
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


def _user_data_base() -> Path:
    if sys.platform == "win32":
        return Path(os.environ.get("APPDATA") or str(Path.home()))
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support"
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")


def data_dir() -> Path:
    """Di norma: Windows %APPDATA%\\OpenAmbient, macOS ~/Library/Application Support/OpenAmbient
    (le impostazioni sopravvivono a un aggiornamento che sostituisce la cartella dell'app).
    Modalità chiavetta: se accanto all'app crei il file «portable.txt», i dati restano nella sottocartella «data»."""
    if (app_dir() / "portable.txt").exists():
        p = app_dir() / "data"
    else:
        base = _user_data_base()
        p = base / "OpenAmbient"
        # migrazione dalle versioni precedenti: AmbiScape PC, oppure portable ≤ 1.6 che salvava in «data»
        # accanto all'exe (il file resta lì come copia, nulla viene cancellato)
        if not (p / "config.json").exists():
            for old in (app_dir() / "data", base / "AmbiScapePC"):
                if (old / "config.json").is_file():
                    p.mkdir(parents=True, exist_ok=True)
                    (p / "config.json").write_bytes((old / "config.json").read_bytes())
                    break
    p.mkdir(parents=True, exist_ok=True)
    return p


def config_path() -> Path:
    return data_dir() / "config.json"


def _protect(secret: str) -> str:
    """Protegge un token degli hub: Windows → DPAPI (leggibile solo dal tuo utente su questo PC);
    macOS → Portachiavi (il file di configurazione contiene solo un riferimento)."""
    if not secret or secret.startswith(("dpapi:", "keychain:")):
        return secret
    try:
        if sys.platform == "win32":
            import win32crypt
            blob = win32crypt.CryptProtectData(secret.encode(), "OpenAmbient", None, None, None, 0)
            return "dpapi:" + base64.b64encode(blob).decode()
        if sys.platform == "darwin":
            import hashlib
            import keyring
            ref = hashlib.sha256(secret.encode()).hexdigest()[:16]
            keyring.set_password("OpenAmbient", ref, secret)
            return "keychain:" + ref
    except Exception:  # noqa: BLE001  (se non disponibile resta nel file, leggibile solo dal tuo utente)
        pass
    return secret


def _unprotect(value: str) -> str:
    if not value or not value.startswith(("dpapi:", "keychain:")):
        return value
    try:
        if value.startswith("dpapi:"):
            import win32crypt
            return win32crypt.CryptUnprotectData(base64.b64decode(value[6:]), None, None, None, 0)[1].decode()
        import keyring
        return keyring.get_password("OpenAmbient", value[9:]) or ""
    except Exception:  # noqa: BLE001
        return ""


def _cfg_from_dict(raw: dict, unprotect=True) -> AppConfig:
    raw = dict(raw)
    devs = [DeviceConfig(**{k: v for k, v in d.items() if k in DeviceConfig.__dataclass_fields__})
            for d in raw.pop("devices", [])]
    for d in devs:
        d.token = _unprotect(d.token) if unprotect else str(d.token or "")
    cfg = AppConfig(**{k: v for k, v in raw.items() if k in AppConfig.__dataclass_fields__})
    cfg.devices = devs
    return cfg


def load_config() -> AppConfig:
    try:
        return _cfg_from_dict(json.loads(config_path().read_text(encoding="utf-8")))
    except Exception:
        return AppConfig()


# --------------------------------------------------------------------------- esporta / importa

BACKUP_FORMAT = 1
BACKUP_MAX_BYTES = 2_000_000


def export_config(cfg: AppConfig, path, include_keys: bool = True) -> int:
    """Salva luci, profili e impostazioni in un file .json da reimportare su un altro PC.
    Le chiavi di abbinamento (Hue, Nanoleaf, Home Assistant…) sono in chiaro: il file va tenuto privato."""
    data = asdict(cfg)
    data["openrgb_path"] = ""            # percorso di questo PC: sull'altro si ricerca da solo
    for d in data.get("devices", []):
        if not include_keys:
            d["token"] = ""
    doc = {"app": "OpenAmbient", "format": BACKUP_FORMAT, "exported": time.strftime("%Y-%m-%d %H:%M"),
           "config": data}
    Path(path).write_text(json.dumps(doc, indent=2, ensure_ascii=False), encoding="utf-8")
    if os.name == "posix":
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
    return len(cfg.devices)


def import_config(path) -> AppConfig:
    """Legge un file esportato da OpenAmbient. Solleva ValueError se il file non è valido."""
    p = Path(path)
    if p.stat().st_size > BACKUP_MAX_BYTES:
        raise ValueError(t("file troppo grande: non è un backup di OpenAmbient"))
    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:  # noqa: BLE001
        raise ValueError(t("file non leggibile ({e})", e=e)) from e
    if not isinstance(doc, dict) or doc.get("app") != "OpenAmbient" or not isinstance(doc.get("config"), dict):
        raise ValueError(t("questo file non è un backup di OpenAmbient"))
    if int(doc.get("format", 0)) > BACKUP_FORMAT:
        raise ValueError(t("backup creato da una versione più nuova: aggiorna OpenAmbient"))
    raw = doc["config"]
    devs = raw.get("devices", [])
    if not isinstance(devs, list) or not all(isinstance(d, dict) and isinstance(d.get("kind"), str) for d in devs):
        raise ValueError(t("elenco luci non valido nel file"))
    try:
        cfg = _cfg_from_dict(raw, unprotect=False)
    except Exception as e:  # noqa: BLE001
        raise ValueError(t("impostazioni non valide nel file ({e})", e=e)) from e
    # tipi base: un file modificato a mano non deve far cadere l'app
    defaults = AppConfig()
    for k in AppConfig.__dataclass_fields__:
        if k == "devices":
            continue
        dv, v = getattr(defaults, k), getattr(cfg, k)
        if isinstance(dv, bool):
            ok = isinstance(v, bool)
        elif isinstance(dv, (int, float)):
            ok = isinstance(v, (int, float)) and not isinstance(v, bool)
        else:
            ok = isinstance(v, type(dv))
        if not ok:
            setattr(cfg, k, dv)
    dd = DeviceConfig(kind="wiz", ip="")
    for d in cfg.devices:
        for k in DeviceConfig.__dataclass_fields__:
            dv, v = getattr(dd, k), getattr(d, k)
            if isinstance(dv, bool):
                ok = isinstance(v, bool)
            elif isinstance(dv, (int, float)):
                ok = isinstance(v, (int, float)) and not isinstance(v, bool)
            elif dv is None:
                ok = True
            else:
                ok = isinstance(v, type(dv))
            if not ok:
                setattr(d, k, dv)
    return cfg


def save_config(cfg: AppConfig) -> None:
    data = asdict(cfg)
    for d in data.get("devices", []):
        d["token"] = _protect(d.get("token", ""))
    path = config_path()
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    if os.name == "posix":
        try:
            os.chmod(path, 0o600)            # macOS/Linux: leggibile solo dal tuo utente
        except OSError:
            pass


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
    if zone == "centro" or zone.startswith("bordo"):
        y0, y1, x0, x1 = zone_rect(h, w, zone)
        return frame[y0:y1, x0:x1]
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
    # i colori quasi neutri (bianchi, grigi, pelle chiara) restano tenui: niente tinte inventate
    knee = 0.18
    s = s if s < knee else min(1.0, knee + (s - knee) * saturation)
    r, g, b = colorsys.hsv_to_rgb(h, s, 1.0)
    return (r * 255.0, g * 255.0, b * 255.0)


def led_correct(rgb, gamma: float) -> np.ndarray:
    """Gli schermi lavorano in sRGB, i LED sono lineari: senza correzione i colori misti
    (arancio, rosa, viola...) sui LED risultano slavati o con la tinta spostata."""
    c = np.clip(np.asarray(rgb, dtype=np.float32) / 255.0, 0, 1)
    return (c ** max(0.5, gamma)) * 255.0


def white_balance(rgb, dev: "DeviceConfig") -> np.ndarray:
    """Corregge la tinta propria dei LED di una luce (es. bianco che tira al blu): guadagno per canale."""
    gains = np.array([dev.wb_r, dev.wb_g, dev.wb_b], dtype=np.float32) / 100.0
    if np.all(gains == 1.0):
        return np.asarray(rgb, dtype=np.float32)
    return np.asarray(rgb, dtype=np.float32) * gains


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
    eh, ew = max(1, round(h * EDGE)), max(1, round(w * EDGE))
    return {"sinistra": (0, h, 0, qw), "destra": (0, h, w - qw, w), "alto": (0, qh, 0, w),
            "basso": (h - qh, h, 0, w), "centro": (h // 4, h - h // 4 or h, w // 4, w - w // 4 or w),
            "bordo sinistro": (0, h, 0, ew), "bordo destro": (0, h, w - ew, w),
            "bordo alto": (0, eh, 0, w), "bordo basso": (h - eh, h, 0, w),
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
    """Somme cumulative del fotogramma: il colore di qualsiasi zona rettangolare si calcola con poche letture,
    qualunque sia la sua grandezza e il numero di luci/zone.

    Due metodi:
    - "media": media pesata (i pixel saturi e luminosi contano di più);
    - "dominante": raggruppa i pixel colorati per tinta (12 fasce) e prende la tinta prevalente della zona.
      Così un'immagine blu con un dettaglio arancione resta blu, invece di diventare un grigio/viola
      che sullo schermo non c'è."""

    BINS = 12

    def __init__(self, frame: np.ndarray, method: str = "dominante"):
        px = frame.astype(np.float32)
        mx = px.max(axis=2)
        mn = px.min(axis=2)
        sat = (mx - mn) / (mx + 1e-6)
        wgt = 0.05 + sat * (mx / 255.0) ** 2
        self.h, self.w = mx.shape
        self.method = method
        self.iw = self._integral(wgt)
        self.ic = self._integral(px * wgt[..., None])
        self.im = self._integral(mx)
        if method == "dominante":
            # istogramma delle tinte su blocchi di pochi pixel (≈50 colonne): veloce anche a risoluzione alta
            bs = self.bs = max(2, self.w // 48)
            bh, bw = -(-self.h // bs), -(-self.w // bs)
            if bs > 1:
                pad = np.pad(px, ((0, bh * bs - self.h), (0, bw * bs - self.w), (0, 0)), mode="edge")
                small = pad.reshape(bh, bs, bw, bs, 3).mean(axis=(1, 3))
            else:
                small = px
            smx, smn = small.max(axis=2), small.min(axis=2)
            ssat = (smx - smn) / (smx + 1e-6)
            r, g, b = small[..., 0], small[..., 1], small[..., 2]
            d = np.maximum(smx - smn, 1e-6)
            hue = np.where(smx == r, ((g - b) / d) % 6, np.where(smx == g, (b - r) / d + 2, (r - g) / d + 4)) / 6.0
            colorful = (ssat > 0.2) & (smx > 30)
            cw = np.where(colorful, ssat * (smx / 255.0) ** 2, 0.0)
            cell = (np.arange(bh * bw).reshape(bh, bw) * self.BINS
                    + np.floor(hue * self.BINS).astype(np.int64) % self.BINS).ravel()
            n = bh * bw * self.BINS
            wv = cw.ravel()
            planes = np.stack([np.bincount(cell, weights=wv, minlength=n)] +
                              [np.bincount(cell, weights=small[..., ch].ravel() * wv, minlength=n) for ch in range(3)],
                              axis=-1).reshape(bh, bw, self.BINS, 4)
            self.ib = self._integral(planes)
            self.icov = self._integral(colorful.astype(np.float32))

    @staticmethod
    def _integral(a):
        out = np.zeros((a.shape[0] + 1, a.shape[1] + 1) + a.shape[2:], dtype=np.float64)
        out[1:, 1:] = a.cumsum(0).cumsum(1)
        return out

    @staticmethod
    def _sum(ii, y0, y1, x0, x1):
        return ii[y1, x1] - ii[y0, x1] - ii[y1, x0] + ii[y0, x0]

    def color(self, rect):
        c, lv = self.colors([rect])
        return c[0], float(lv[0])

    def colors(self, rects):
        """Colore e luminosità (0-1) di molte zone in un colpo solo (calcolo vettoriale)."""
        r = np.asarray(rects, dtype=np.int64).reshape(-1, 4)
        y0, y1, x0, x1 = r[:, 0], np.maximum(r[:, 1], r[:, 0] + 1), r[:, 2], np.maximum(r[:, 3], r[:, 2] + 1)
        area = ((y1 - y0) * (x1 - x0)).astype(np.float64)

        def S(ii, a0, a1, b0, b1):
            return ii[a1, b1] - ii[a0, b1] - ii[a1, b0] + ii[a0, b0]
        wsum = S(self.iw, y0, y1, x0, x1)
        mean = S(self.ic, y0, y1, x0, x1) / np.maximum(wsum, 1e-9)[:, None]
        level = S(self.im, y0, y1, x0, x1) / area / 255.0
        if self.method != "dominante":
            return mean.astype(np.float32), level
        bs = self.bs
        by0, bx0 = y0 // bs, x0 // bs
        by1, bx1 = np.maximum(-(-y1 // bs), by0 + 1), np.maximum(-(-x1 // bs), bx0 + 1)
        coverage = S(self.icov, by0, by1, bx0, bx1) / ((by1 - by0) * (bx1 - bx0))   # quota di pixel colorati
        b = S(self.ib, by0, by1, bx0, bx1)                                         # (N, BINS, 4)
        w = b[..., 0]
        near = w + np.roll(w, 1, axis=1) + np.roll(w, -1, axis=1)                   # fascia + vicine (cerchio)
        k = np.argmax(near, axis=1)
        idx = np.stack([(k - 1) % self.BINS, k, (k + 1) % self.BINS], axis=1)
        sel = np.take_along_axis(b, idx[..., None], axis=1).sum(axis=1)            # (N, 4)
        dom = sel[:, 1:] / np.maximum(sel[:, :1], 1e-9)
        # zona quasi neutra (bianchi, grigi): resta la media; poco colore: il colore pesa meno
        mix = np.clip(coverage / 0.15, 0.0, 1.0)
        mix[coverage < 0.04] = 0.0
        out = dom * mix[:, None] + mean * (1 - mix[:, None])
        return out.astype(np.float32), level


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
            "logitech": "tastiera", "corsair": "ram", "nanoleaf": "strisce", "lotus": "strisce", "goveeble": "lampadina"}.get(d.kind, "lampadina")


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
    """Audio per il profilo Musica.
    Windows: l'audio in uscita dal PC (loopback WASAPI).
    macOS: il sistema non permette di registrare l'uscita direttamente: se è installato il dispositivo
    virtuale gratuito «BlackHole» si usa quello, altrimenti il microfono (le luci reagiscono al suono nella stanza)."""

    def __init__(self):
        self.rate = 48000
        self.channels = 2
        self._pa = self._stream = self._rec = self._sd = None
        if sys.platform == "darwin":
            self._open_mac()
            return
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

    def _open_mac(self):
        import sounddevice as sd
        dev = None
        for i, info in enumerate(sd.query_devices()):
            if info.get("max_input_channels", 0) > 0 and "blackhole" in info["name"].lower():
                dev = i
                break
        info = sd.query_devices(dev, "input")
        self.rate = int(info["default_samplerate"])
        self.channels = max(1, min(2, int(info["max_input_channels"])))
        self._sd = sd.InputStream(device=dev, channels=self.channels, samplerate=self.rate, blocksize=1024,
                                  dtype="float32")
        self._sd.start()
        self.source = info["name"]

    def read(self, n: int = 1024) -> np.ndarray:
        if self._sd is not None:
            data, _ = self._sd.read(n)
            return data.mean(axis=1)
        if self._stream is not None:
            raw = self._stream.read(n, exception_on_overflow=False)
            data = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
            return data.reshape(-1, self.channels).mean(axis=1)
        return self._rec.record(numframes=n).mean(axis=1)

    def close(self):
        try:
            if self._sd is not None:
                self._sd.stop()
                self._sd.close()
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


def no_cursor_flicker() -> None:
    """Windows: la cattura dello schermo con il flag CAPTUREBLT fa sfarfallare il cursore del mouse
    (su alcuni PC compare un secondo cursore lampeggiante nell'angolo in alto a sinistra).
    Senza quel flag la cattura resta identica per giochi, video e desktop; si perdono solo le finestre
    «a strati» speciali (alcune sovrimpressioni), che per l'ambilight non servono."""
    if sys.platform != "win32":
        return
    for mod in ("mss.windows.gdi", "mss.windows"):
        try:
            import importlib
            m = importlib.import_module(mod)
            if hasattr(m, "CAPTUREBLT"):
                m.CAPTUREBLT = 0
        except Exception:  # noqa: BLE001
            pass


class SyncEngine:
    def __init__(self, cfg: AppConfig):
        self.cfg = cfg
        self._thread = None
        self._stop = threading.Event()
        self.preview: dict[int, tuple] = {}   # id(DeviceConfig) -> (sorgente, luce, intensità)
        self.status = t("Fermo")
        self.measured_fps = 0.0
        self.failed: list[str] = []
        self._pending: list = []
        self._ops: list = []          # luci accese/spente dalla scheda mentre il motore gira

    def set_enabled(self, d: "DeviceConfig", on: bool) -> None:
        """Accende o spegne una sola luce senza fermare le altre."""
        self._ops.append((d, bool(on)))

    def _apply_ops(self, states: list) -> None:
        while self._ops:
            d, on = self._ops.pop(0)
            idx = next((i for i, st in enumerate(states) if st.cfg is d), None)
            if on and idx is None:
                self._pending = [x for x in self._pending if x is not d]
                try:
                    states.append(self._connect(d))
                except Exception as e:  # noqa: BLE001
                    self.failed.append(f"{d.name or d.kind}: {e}")
                    self._pending.append(d)
            elif not on:
                self._pending = [x for x in self._pending if x is not d]
                self.preview.pop(id(d), None)
                if idx is not None:
                    st = states.pop(idx)

                    def off(st=st):
                        fade_states([st], 0.6, self._send)
                        try:
                            st.dev.stop()
                            st.dev.close()
                        except Exception:  # noqa: BLE001
                            pass
                    threading.Thread(target=off, daemon=True).start()

    @property
    def pending(self) -> list:
        """Luci che al momento non rispondono (vengono riprovate da sole ogni RETRY_S secondi)."""
        return list(self._pending)

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> None:
        if self.running:
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self, fade: float = 0.0) -> None:
        """Ferma il motore. Con fade > 0 le luci si spengono in dissolvenza (es. spegnimento del PC)."""
        self._fade = max(0.0, float(fade))
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=3 + self._fade + 3)
        self._thread = None
        self._fade = 0.0

    RETRY_S = 10.0     # ogni quanto si riprova a collegare le luci non raggiungibili (es. OpenRGB/iCUE ancora in avvio)

    def _connect(self, d: "DeviceConfig"):
        st = _DevState(d)
        try:
            st.dev.start(st.cfg)
        except Exception as e:  # noqa: BLE001
            st.error = str(e)
        return st

    def _retry_failed(self, states: list) -> None:
        self._apply_ops(states)
        self._retry_pending(states)

    def _retry_pending(self, states: list) -> None:
        """Riprova le luci che all'avvio non rispondevano: utile all'accensione del PC, quando i programmi
        delle periferiche (OpenRGB, iCUE, Synapse…) partono dopo OpenAmbient."""
        now = time.monotonic()
        if not self._pending or now - self._last_retry < self.RETRY_S:
            return
        self._last_retry = now
        still, failed = [], []
        for d in self._pending:
            if not d.enabled:
                continue
            try:
                states.append(self._connect(d))
            except Exception as e:  # noqa: BLE001
                still.append(d)
                failed.append(f"{d.name or d.kind}: {e}")
        self._pending, self.failed = still, failed

    def _run(self) -> None:
        states, self.failed, self._pending = [], [], []
        self._last_retry = time.monotonic()
        for d in self.cfg.devices:
            if not d.enabled:
                continue
            try:
                states.append(self._connect(d))
            except Exception as e:  # noqa: BLE001  (es. Synapse/G HUB chiusi): le altre luci continuano
                self.failed.append(f"{d.name or d.kind}: {e}")
                self._pending.append(d)
        try:
            if self.cfg.mode == "musica":
                self._run_music(states)
            else:
                self._run_screen(states)
        except Exception as e:  # noqa: BLE001
            self.status = t("Errore: {e}", e=e)
        finally:
            if getattr(self, "_fade", 0.0) > 0:
                fade_states(states, self._fade, self._send)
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
        no_cursor_flicker()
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
                self._retry_failed(states)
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
                self._retry_failed(states)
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
                segs = white_balance(led_correct(st.segs, cfg.gamma) if st.dev.linear_output else st.segs, d)
                self._safe(st, lambda: st.dev.set_segments(segs, st.bri))
                st.last_send = now
        else:
            st.rgb = rgb_t if st.rgb is None else st.rgb * a + rgb_t * (1 - a)
            due = now - st.last_send >= 1.0 / max(1.0, d.max_rate)
            changed = (st.sent_rgb is None or np.abs(st.rgb - st.sent_rgb).max() > 3
                       or abs(st.bri - st.sent_bri) > 1)
            if due and (changed or now - st.last_send > 2.0):
                self._safe(st, lambda: self._send(st, st.rgb, st.bri))
                st.last_send, st.sent_rgb, st.sent_bri = now, st.rgb.copy(), st.bri
        self.preview[id(d)] = (tuple(int(c) for c in source_rgb), tuple(int(c) for c in st.rgb), st.bri)

    def _send(self, st, rgb, bri, segs=None) -> None:
        """Invia un colore a una luce con le correzioni (gamma LED, bilanciamento del bianco, WiZ)."""
        cfg, d = self.cfg, st.cfg
        if segs is not None:
            segs = white_balance(led_correct(segs, cfg.gamma) if st.dev.linear_output else segs, d)
            st.dev.set_segments(segs, bri)
            return
        led = white_balance(led_correct(rgb, cfg.gamma) if st.dev.linear_output else rgb, d)
        if isinstance(st.dev, WizLight):
            out, extra = wiz_output(led, d)
            st.dev.set_color(out, bri, extra)
        else:
            st.dev.set_color(led, bri)

    def _process(self, frame: np.ndarray, states: list[_DevState]) -> None:
        cfg = self.cfg
        now = time.monotonic()
        thr = cfg.black_threshold / 255.0
        fs = FrameStats(frame, cfg.color_method)
        # tutte le zone (luci e loro segmenti) calcolate insieme in un'unica operazione
        plan, rects = [], []
        for st in states:
            d = st.cfg
            if not d.enabled:
                continue
            rect = zone_rect(fs.h, fs.w, d.zone)
            segs = (segment_rects(rect, d.segments, d.segment_layout, d.reverse)
                    if st.dev.supports_segments and st.dev.segment_mode else [])
            plan.append((st, rect, len(rects), len(segs)))
            rects.append(rect)
            rects.extend(segs)
        if not plan:
            return
        all_c, all_l = fs.colors(rects)
        for st, rect, i0, nseg in plan:
            d = st.cfg
            color, level = all_c[i0], float(all_l[i0])
            black = level < thr
            bri_t = target_brightness(d, level, black, cfg.master)
            fallback = dark_rgb(st) if black else None
            if black and fallback is None:
                bri_t = 0.0                                   # scelta "Spenta"
            seg_t = None
            if st.dev.supports_segments and st.dev.segment_mode:
                parts = []
                prev = st.lit_segs if st.lit_segs is not None and len(st.lit_segs) == nseg else None
                for k in range(nseg):
                    c, lv = all_c[i0 + 1 + k], float(all_l[i0 + 1 + k])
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


# --------------------------------------------------------------------------- spegnimento in dissolvenza

def _fade_steps(seconds: float, rate: float) -> int:
    return int(max(3, min(seconds * 12, seconds * max(1.0, rate))))


def _fade_light(step, power_off, seconds: float, rate: float) -> None:
    """Abbassa la luce in `seconds` secondi (curva morbida) e poi la spegne."""
    n = _fade_steps(seconds, rate)
    dt = seconds / n
    for i in range(1, n + 1):
        k = (1.0 - i / n) ** 2
        try:
            step(k)
        except Exception:  # noqa: BLE001
            break
        time.sleep(dt)
    try:
        power_off()
    except Exception:  # noqa: BLE001
        pass


def _parallel(jobs, timeout: float) -> None:
    th = [threading.Thread(target=j, daemon=True) for j in jobs]
    for x in th:
        x.start()
    end = time.monotonic() + timeout
    for x in th:
        x.join(max(0.0, end - time.monotonic()))


def fade_states(states, seconds: float, send) -> None:
    """Dissolvenza delle luci gestite dal motore, tutte insieme, partendo dal colore attuale."""
    def job(st):
        rgb = st.rgb if st.rgb is not None else st.lit_rgb
        bri = st.bri if st.bri is not None else 0.0
        segs = st.segs if (st.segs is not None and st.dev.supports_segments and st.dev.segment_mode) else None
        if rgb is None or bri <= 0:
            step = lambda k: None  # noqa: E731
        elif segs is not None:
            step = lambda k: send(st, rgb, max(1.0, bri * k), segs)  # noqa: E731
        else:
            step = lambda k: send(st, rgb, max(1.0, bri * k))  # noqa: E731
        _fade_light(step, lambda: st.dev.power(False), seconds, st.cfg.max_rate)
    _parallel([lambda st=st: job(st) for st in states if st.error is None or st.rgb is not None], seconds + 3)


def device_power(d: "DeviceConfig", on: bool) -> None:
    """Accende/spegne subito una luce quando il motore è fermo (interruttore sulla scheda)."""
    dev = make_device(d)
    try:
        if hasattr(dev, "wait_ready") and not dev.wait_ready(10.0):
            return
        dev.power(on)
        if hasattr(dev, "flush"):
            dev.flush(2.0)
    except Exception:  # noqa: BLE001
        pass
    finally:
        try:
            dev.close()
        except Exception:  # noqa: BLE001
            pass


def lights_off(cfg: AppConfig, seconds: float = 0.0, white: tuple | None = None) -> None:
    """Spegne tutte le luci attive quando il motore è fermo. Con `white` = (kelvin, intensità) parte da
    quella luce fissa e la abbassa in dissolvenza (profili Lavoro / Relax)."""
    def job(d):
        dev = make_device(d)
        try:
            if hasattr(dev, "wait_ready") and not dev.wait_ready(min(8.0, 3.0 + seconds)):
                return
            if white and seconds > 0:
                k0, b0 = white
                _fade_light(lambda k: dev.set_white(k0, max(1.0, b0 * k)), lambda: dev.power(False),
                            seconds, d.max_rate)
            else:
                dev.power(False)
            if hasattr(dev, "flush"):
                dev.flush(2.0)
        except Exception:  # noqa: BLE001
            pass
        finally:
            try:
                dev.close()
            except Exception:  # noqa: BLE001
                pass
    _parallel([lambda d=d: job(d) for d in cfg.devices if d.enabled], seconds + 10)


def test_device(cfg: DeviceConfig) -> str:
    """Lampeggia rosso, verde, blu per riconoscere la luce. Ritorna un breve esito."""
    dev = make_device(cfg)
    try:
        if hasattr(dev, "wait_ready") and not dev.wait_ready(25.0):     # Bluetooth: prima il collegamento
            raise OSError(getattr(dev, "error", None) or t("la striscia Bluetooth non risponde"))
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

def static_light(cfg: AppConfig, kelvin: int | None = None, bri: int | None = None, only=None) -> None:
    """Luce bianca normale da stanza su tutte le luci attive (o solo su `only`)."""
    kelvin = kelvin or cfg.static_temp
    bri = bri or cfg.static_bri
    # le strisce Bluetooth per ultime: il collegamento richiede qualche secondo
    for d in sorted(only or cfg.devices, key=lambda x: x.kind in ("lotus", "goveeble")):
        if not d.enabled:
            continue
        dev = make_device(d)
        try:
            if hasattr(dev, "wait_ready"):
                dev.wait_ready(25.0)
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
            "asus": 30, "razer": 20, "logitech": 30, "corsair": 30, "lotus": 15, "goveeble": 15}
FAST_KINDS = {"govee", "wled", "lifx", "openrgb", "asus", "razer", "logitech", "corsair", "lotus", "goveeble"}


def kind_settings(profile: str, kind: str) -> dict:
    """Regolazioni di un profilo pronto per un tipo di luce."""
    p = BUILTIN_PROFILES.get(profile)
    if not p or "wiz" not in p:
        p = BUILTIN_PROFILES[DEFAULT_PROFILE]
    base = dict(p.get(kind) or p["govee" if kind in FAST_KINDS else "wiz"])
    base["max_rate"] = min(base.get("max_rate", 10), MAX_RATE.get(kind, 10))
    return base
