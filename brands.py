"""OpenAmbient - altre marche: Philips Hue, IKEA Dirigera, Nanoleaf, WLED, LIFX, Yeelight, Home Assistant.

Tutte comandate in rete locale (nessun cloud). I sistemi con hub (Hue, IKEA, Nanoleaf) richiedono un
abbinamento una tantum premendo un pulsante sul dispositivo; Home Assistant usa un token.
"""
from __future__ import annotations

from i18n import t
import base64
import colorsys
import hashlib
import json
import os
import secrets
import socket
import ssl
import struct
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

HUE_SCHEME = "https"          # il bridge Hue accetta https con certificato autofirmato
DIRIGERA_SCHEME = "https"
YEELIGHT_MUSIC_PORT = 55440
_CTX = ssl._create_unverified_context()   # hub locali: certificati autofirmati

KIND_LABELS = {
    "wiz": "WiZ", "govee": "Govee", "hue": "Philips Hue", "dirigera": "IKEA (Dirigera)",
    "nanoleaf": "Nanoleaf", "wled": "WLED", "lifx": "LIFX", "yeelight": "Yeelight",
    "ha": "Home Assistant",
    "asus": "PC · ASUS Aura (scheda madre, GPU, ARGB)", "razer": "PC · Razer Chroma",
    "logitech": "PC · Logitech G", "corsair": "PC · Corsair iCUE (RAM, ventole…)",
    "openrgb": "PC · OpenRGB (tutte le periferiche)",
    "bequiet": "PC · be quiet! (cooler e ventole ARGB)",
    "lotus": "Lotus Lantern / ELK-BLEDOM (Bluetooth)",
    "goveeble": "Govee (Bluetooth)",
}
# voci del menu che usano un altro sistema: be quiet! non ha un suo programma, i suoi LED ARGB
# sono collegati alla scheda madre (o a un hub ARGB) e si comandano tramite OpenRGB
KIND_ALIASES = {"bequiet": "openrgb"}
PC_KINDS = {"asus", "razer", "logitech", "corsair"}
BLE_KINDS = {"lotus", "goveeble"}                              # strisce Bluetooth: si cercano, niente IP
HUB_KINDS = {"hue", "dirigera", "nanoleaf", "ha", "openrgb", "bequiet"} | PC_KINDS | BLE_KINDS      # richiedono collegamento
WINDOWS_ONLY = {"asus", "razer", "logitech"}        # kit dei produttori disponibili solo su Windows


def available_kinds() -> list[str]:
    """Tipi di luce utilizzabili su questo sistema operativo."""
    import sys
    return [k for k in KIND_LABELS if sys.platform == "win32" or k not in WINDOWS_ONLY]


# --------------------------------------------------------------------------- utilità

def http_json(method, url, body=None, headers=None, timeout=3.0, form=False):
    h = dict(headers or {})
    data = None
    if body is not None:
        if form:
            data = urllib.parse.urlencode(body).encode()
            h["Content-Type"] = "application/x-www-form-urlencoded"
        else:
            data = json.dumps(body).encode()
            h["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, method=method, headers=h)
    ctx = None
    if url.startswith("https"):
        # i dispositivi di casa usano certificati autofirmati: accettali solo in rete locale,
        # verso Internet (es. discovery.meethue.com) la verifica resta attiva
        ctx = _CTX if _is_local(urllib.parse.urlsplit(url).hostname or "") else ssl.create_default_context()
    with urllib.request.urlopen(req, timeout=timeout, context=ctx) as r:
        txt = r.read().decode("utf-8", "replace")
    return json.loads(txt) if txt.strip() else None


def _is_local(host: str) -> bool:
    import ipaddress
    if host in ("localhost",) or host.endswith(".local") or host.endswith(".lan"):
        return True
    try:
        a = ipaddress.ip_address(host)
        return a.is_private or a.is_loopback or a.is_link_local
    except ValueError:
        return False


def _host(ip: str, port: int) -> str:
    return ip if ":" in ip else f"{ip}:{port}"


def local_ip() -> str:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def hsv01(rgb):
    r, g, b = (max(0.0, min(255.0, float(c))) / 255.0 for c in rgb)
    return colorsys.rgb_to_hsv(r, g, b)


def kelvin_to_rgb(k: float):
    t = max(1000.0, min(40000.0, k)) / 100.0
    import math
    r = 255.0 if t <= 66 else 329.698727446 * ((t - 60) ** -0.1332047592)
    g = (99.4708025861 * math.log(t) - 161.1195681661) if t <= 66 else 288.1221695283 * ((t - 60) ** -0.0755148492)
    b = 255.0 if t >= 66 else (0.0 if t <= 19 else 138.5177312231 * math.log(t - 10) - 305.0447927307)
    return tuple(int(max(0, min(255, c))) for c in (r, g, b))


class LatestSender:
    """Invia comandi HTTP in un thread separato tenendo solo l'ultimo: se l'hub è lento
    i comandi vecchi vengono scartati invece di accumulare ritardo."""

    def __init__(self):
        self._job = None
        self._lock = threading.Lock()
        self._ev = threading.Event()
        self._idle = threading.Event()
        self._idle.set()
        self._stop = False
        self.error = None
        threading.Thread(target=self._run, daemon=True).start()

    def submit(self, fn):
        with self._lock:
            self._job = fn
            self._idle.clear()
        self._ev.set()

    def _run(self):
        while not self._stop:
            self._ev.wait(0.5)
            self._ev.clear()
            with self._lock:
                job, self._job = self._job, None
            if job:
                try:
                    job()
                    self.error = None
                except Exception as e:  # noqa: BLE001
                    self.error = str(e)
            with self._lock:
                if self._job is None:
                    self._idle.set()

    def close(self, timeout=2.0):
        self._idle.wait(timeout)
        self._stop = True
        self._ev.set()


class BaseLight:
    linear_output = False      # True = LED "grezzi" (serve la correzione colore dell'app)
    supports_segments = False
    segment_mode = False

    def start(self, cfg):
        self.power(True)

    def stop(self):
        pass

    def close(self):
        pass


def _ssdp(st: str, port: int, local_ips, timeout=2.0):
    """Ricerca SSDP/UPnP: ritorna {ip: intestazioni}."""
    msg = (f"M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:{port}\r\nMAN: \"ssdp:discover\"\r\n"
           f"MX: 1\r\nST: {st}\r\n\r\n").encode()
    socks = []
    for ip in local_ips:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(ip))
            s.bind((ip, 0))
            s.settimeout(0.3)
            s.sendto(msg, ("239.255.255.250", port))
            socks.append(s)
        except OSError:
            s.close()
    found = {}
    end = time.monotonic() + timeout
    while time.monotonic() < end and socks:
        for s in socks:
            try:
                data, (ip, _) = s.recvfrom(4096)
            except OSError:
                continue
            hdr = {}
            for line in data.decode("utf-8", "replace").split("\r\n")[1:]:
                if ":" in line:
                    k, v = line.split(":", 1)
                    hdr[k.strip().lower()] = v.strip()
            found[ip] = hdr
    for s in socks:
        s.close()
    return found


def _subnet(ip):
    base = ip.rsplit(".", 1)[0]
    return [f"{base}.{i}" for i in range(1, 255)]


# --------------------------------------------------------------------------- Philips Hue

def rgb_to_xy(rgb):
    def lin(c):
        c = max(0.0, min(1.0, c / 255.0))
        return ((c + 0.055) / 1.055) ** 2.4 if c > 0.04045 else c / 12.92
    r, g, b = (lin(float(c)) for c in rgb)
    x = r * 0.664511 + g * 0.154324 + b * 0.162028
    y = r * 0.283881 + g * 0.668433 + b * 0.047685
    z = r * 0.000088 + g * 0.072310 + b * 0.986039
    s = x + y + z
    return (0.3227, 0.329) if s <= 0 else (round(x / s, 4), round(y / s, 4))


class HueLight(BaseLight):
    """Lampade Hue tramite il Bridge (API locale v1). Max ~10 comandi/s per bridge."""

    def __init__(self, cfg):
        self.url = f"{HUE_SCHEME}://{cfg.ip}/api/{cfg.token}/lights/{cfg.light_id}/state"
        self.tx = LatestSender()

    def _put(self, body):
        self.tx.submit(lambda: http_json("PUT", self.url, body, timeout=2))

    def power(self, on):
        self._put({"on": bool(on)})

    def set_color(self, rgb, brightness, extra=None):
        self._put({"on": True, "xy": list(rgb_to_xy(rgb)),
                   "bri": int(max(1, min(254, round(brightness * 2.54)))), "transitiontime": 1})

    def set_white(self, kelvin, brightness):
        self._put({"on": True, "ct": int(max(153, min(500, round(1e6 / kelvin)))),
                   "bri": int(max(1, min(254, round(brightness * 2.54))))})

    def close(self):
        self.tx.close()


def hue_pair(ip):
    """Ritorna lo username se il pulsante del bridge è stato premuto, altrimenti None."""
    res = http_json("POST", f"{HUE_SCHEME}://{ip}/api", {"devicetype": "openambient#pc"})
    item = (res or [{}])[0]
    return item.get("success", {}).get("username")


def hue_lights(ip, token):
    data = http_json("GET", f"{HUE_SCHEME}://{ip}/api/{token}/lights") or {}
    return [{"light_id": k, "name": v.get("name", f"Hue {k}"), "color": "xy" in v.get("state", {})}
            for k, v in data.items()]


# --------------------------------------------------------------------------- IKEA Dirigera

class DirigeraLight(BaseLight):
    """Lampade IKEA tramite hub DIRIGERA (API locale https:8443, token bearer). Zigbee: aggiornamenti lenti."""

    def __init__(self, cfg):
        self.url = f"{DIRIGERA_SCHEME}://{_host(cfg.ip, 8443)}/v1/devices/{cfg.light_id}"
        self.hdr = {"Authorization": f"Bearer {cfg.token}"}
        self.tx = LatestSender()
        self._last_level = None

    def _patch(self, attrs_list):
        def job():
            for attrs in attrs_list:
                http_json("PATCH", self.url, [{"attributes": attrs}], self.hdr, timeout=3)
        self.tx.submit(job)

    def power(self, on):
        self._patch([{"isOn": bool(on)}])

    def set_color(self, rgb, brightness, extra=None):
        h, s, _ = hsv01(rgb)
        level = int(max(1, min(100, round(brightness))))
        attrs = [{"colorHue": round(h * 359, 1), "colorSaturation": round(s, 3)}]
        if level != self._last_level:
            attrs.append({"lightLevel": level})
            self._last_level = level
        self._patch(attrs)

    def set_white(self, kelvin, brightness):
        self._patch([{"isOn": True}, {"colorTemperature": int(kelvin)},
                     {"lightLevel": int(max(1, min(100, brightness)))}])

    def close(self):
        self.tx.close()


def dirigera_start_pair(ip):
    verifier = secrets.token_urlsafe(96)[:128]
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    q = urllib.parse.urlencode({"audience": "homesmart.local", "response_type": "code",
                                "code_challenge": challenge, "code_challenge_method": "S256"})
    res = http_json("GET", f"{DIRIGERA_SCHEME}://{_host(ip, 8443)}/v1/oauth/authorize?{q}")
    return res["code"], verifier


def dirigera_finish_pair(ip, code, verifier):
    """Ritorna il token se il pulsante sotto l'hub è stato premuto, altrimenti None."""
    try:
        res = http_json("POST", f"{DIRIGERA_SCHEME}://{_host(ip, 8443)}/v1/oauth/token",
                        {"code": code, "name": socket.gethostname(), "grant_type": "authorization_code",
                         "code_verifier": verifier}, form=True)
        return (res or {}).get("access_token")
    except urllib.error.HTTPError:
        return None


def dirigera_lights(ip, token):
    devs = http_json("GET", f"{DIRIGERA_SCHEME}://{_host(ip, 8443)}/v1/devices",
                     headers={"Authorization": f"Bearer {token}"}) or []
    out = []
    for d in devs:
        if d.get("deviceType") != "light":
            continue
        caps = d.get("capabilities", {}).get("canReceive", [])
        out.append({"light_id": d["id"], "name": d.get("attributes", {}).get("customName") or "IKEA",
                    "color": "colorHue" in caps})
    return out


# --------------------------------------------------------------------------- Nanoleaf

class NanoleafLight(BaseLight):
    def __init__(self, cfg):
        self.url = f"http://{_host(cfg.ip, 16021)}/api/v1/{cfg.token}/state"
        self.tx = LatestSender()

    def _put(self, body):
        self.tx.submit(lambda: http_json("PUT", self.url, body, timeout=2))

    def power(self, on):
        self._put({"on": {"value": bool(on)}})

    def set_color(self, rgb, brightness, extra=None):
        h, s, _ = hsv01(rgb)
        self._put({"on": {"value": True}, "hue": {"value": int(h * 359)}, "sat": {"value": int(s * 100)},
                   "brightness": {"value": int(max(0, min(100, brightness))), "duration": 0}})

    def set_white(self, kelvin, brightness):
        self._put({"on": {"value": True}, "ct": {"value": int(max(1200, min(6500, kelvin)))},
                   "brightness": {"value": int(max(0, min(100, brightness))), "duration": 0}})

    def close(self):
        self.tx.close()


def nanoleaf_pair(ip):
    """Ritorna il token se il tasto di accensione è stato tenuto premuto 5-7 s, altrimenti None."""
    try:
        res = http_json("POST", f"http://{_host(ip, 16021)}/api/v1/new")
        return (res or {}).get("auth_token")
    except urllib.error.HTTPError:
        return None


def nanoleaf_info(ip, token):
    try:
        res = http_json("GET", f"http://{_host(ip, 16021)}/api/v1/{token}") or {}
        return [{"light_id": "", "name": res.get("name", "Nanoleaf"), "color": True}]
    except Exception:  # noqa: BLE001
        return [{"light_id": "", "name": "Nanoleaf", "color": True}]


# --------------------------------------------------------------------------- Home Assistant

class HALight(BaseLight):
    """Qualsiasi luce collegata a Home Assistant (Tapo, Matter, Zigbee, Shelly, ...)."""

    def __init__(self, cfg):
        self.base = cfg.url.rstrip("/")
        self.hdr = {"Authorization": f"Bearer {cfg.token}"}
        self.entity = cfg.light_id
        self.tx = LatestSender()

    def _call(self, service, data):
        body = {"entity_id": self.entity, **data}
        self.tx.submit(lambda: http_json("POST", f"{self.base}/api/services/light/{service}", body, self.hdr))

    def power(self, on):
        self._call("turn_on" if on else "turn_off", {})

    def set_color(self, rgb, brightness, extra=None):
        self._call("turn_on", {"rgb_color": [int(c) for c in rgb],
                               "brightness_pct": int(max(1, min(100, brightness))), "transition": 0.2})

    def set_white(self, kelvin, brightness):
        self._call("turn_on", {"color_temp_kelvin": int(kelvin), "brightness_pct": int(max(1, min(100, brightness)))})

    def close(self):
        self.tx.close()


def ha_lights(url, token):
    states = http_json("GET", f"{url.rstrip('/')}/api/states",
                       headers={"Authorization": f"Bearer {token}"}) or []
    out = []
    for s in states:
        eid = s.get("entity_id", "")
        if not eid.startswith("light."):
            continue
        modes = s.get("attributes", {}).get("supported_color_modes") or []
        out.append({"light_id": eid, "name": s.get("attributes", {}).get("friendly_name", eid),
                    "color": any(m in modes for m in ("rgb", "rgbw", "rgbww", "hs", "xy"))})
    return out


# --------------------------------------------------------------------------- WLED

class WLEDLight(BaseLight):
    """Strisce LED con firmware WLED: protocollo realtime UDP 21324, colori per singolo LED."""
    linear_output = True
    supports_segments = True

    def __init__(self, cfg):
        self.ip = cfg.ip
        self.leds = int(cfg.light_id) if str(cfg.light_id).isdigit() else 0
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.tx = LatestSender()

    def _json(self, body):
        self.tx.submit(lambda: http_json("POST", f"http://{self.ip}/json/state", body, timeout=2))

    def start(self, cfg):
        self.segment_mode = cfg.segment_mode
        if not self.leds:
            try:
                self.leds = int(http_json("GET", f"http://{self.ip}/json/info", timeout=2)["leds"]["count"])
            except Exception:  # noqa: BLE001
                self.leds = 30
        self._json({"on": True, "bri": 255})

    def _send(self, colors):
        flat = bytearray()
        for c in colors:
            flat += bytes(int(max(0, min(255, v))) for v in c)
        n = len(colors)
        if n <= 490:
            self.sock.sendto(bytes([2, 2]) + flat, (self.ip, 21324))          # DRGB
        else:
            for start in range(0, n, 489):                                       # DNRGB a blocchi
                chunk = flat[start * 3:(start + 489) * 3]
                self.sock.sendto(bytes([4, 2, start >> 8, start & 0xFF]) + chunk, (self.ip, 21324))

    def set_color(self, rgb, brightness, extra=None):
        k = max(0.0, min(1.0, brightness / 100.0))
        self._send([[c * k for c in rgb]] * max(1, self.leds or 30))

    def set_segments(self, colors, brightness):
        k = max(0.0, min(1.0, brightness / 100.0))
        n, leds = len(colors), max(1, self.leds or 30)
        self._send([[c * k for c in colors[min(n - 1, i * n // leds)]] for i in range(leds)])

    def power(self, on):
        self._json({"on": bool(on)})

    def set_white(self, kelvin, brightness):
        self._json({"on": True, "live": False, "bri": int(max(1, min(255, brightness * 2.55))),
                    "seg": [{"col": [list(kelvin_to_rgb(kelvin))]}]})

    def close(self):
        self.tx.close()
        self.sock.close()


def discover_wled(local_ips):
    def probe(h):
        try:
            info = http_json("GET", f"http://{h}/json/info", timeout=0.5)
            if isinstance(info, dict) and "leds" in info and info.get("brand", "WLED") == "WLED":
                return {"kind": "wled", "ip": h, "name": info.get("name", "WLED"),
                        "light_id": str(info["leds"].get("count", 0))}
        except Exception:  # noqa: BLE001
            return None
    hosts = [h for ip in local_ips for h in _subnet(ip) if h != ip]
    with ThreadPoolExecutor(64) as ex:
        return [r for r in ex.map(probe, hosts) if r]


# --------------------------------------------------------------------------- LIFX

def lifx_packet(msg_type: int, payload: bytes = b"", source: int = 0x414D4249) -> bytes:
    size = 36 + len(payload)
    proto = 1024 | 0x1000 | 0x2000          # protocollo 1024, addressable, tagged
    frame = struct.pack("<HHI", size, proto, source)
    addr = b"\x00" * 8 + b"\x00" * 6 + bytes([0, 0])
    header = b"\x00" * 8 + struct.pack("<HH", msg_type, 0)
    return frame + addr + header + payload


class LIFXLight(BaseLight):
    """Lampade LIFX: protocollo LAN binario UDP 56700."""

    def __init__(self, cfg):
        self.ip = cfg.ip
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

    def _send(self, t, payload):
        self.sock.sendto(lifx_packet(t, payload), (self.ip, 56700))

    def power(self, on):
        self._send(117, struct.pack("<HI", 65535 if on else 0, 0))

    def set_color(self, rgb, brightness, extra=None):
        h, s, _ = hsv01(rgb)
        bri = int(max(0, min(1, brightness / 100)) * 65535)
        self._send(102, struct.pack("<BHHHHI", 0, int(h * 65535), int(s * 65535), bri, 3500, 60))

    def set_white(self, kelvin, brightness):
        bri = int(max(0, min(1, brightness / 100)) * 65535)
        self._send(102, struct.pack("<BHHHHI", 0, 0, 0, bri, int(max(1500, min(9000, kelvin))), 300))

    def close(self):
        self.sock.close()


def discover_lifx(local_ips, timeout=1.5):
    found = {}
    socks = []
    for ip in local_ips:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        try:
            s.bind((ip, 0))
        except OSError:
            s.close()
            continue
        s.settimeout(0.2)
        pkt = lifx_packet(2)
        for addr in ["255.255.255.255", ip.rsplit(".", 1)[0] + ".255"]:
            try:
                s.sendto(pkt, (addr, 56700))
            except OSError:
                pass
        socks.append(s)
    end = time.monotonic() + timeout
    while time.monotonic() < end and socks:
        for s in socks:
            try:
                data, (ip, _) = s.recvfrom(1024)
            except OSError:
                continue
            if len(data) >= 36 and struct.unpack("<H", data[32:34])[0] == 3:
                found[ip] = {"kind": "lifx", "ip": ip, "name": "LIFX"}
    for s in socks:
        s.close()
    return list(found.values())


# --------------------------------------------------------------------------- Yeelight

class YeelightLight(BaseLight):
    """Lampade Yeelight (attivare 'Controllo LAN' nell'app). Usa la 'music mode' per non avere limiti
    di comandi; se non disponibile, max 1 comando al secondo."""

    def __init__(self, cfg):
        self.ip = cfg.ip
        self.ctrl = None
        self.music = None
        self._last = 0.0
        self._id = 0

    def _ensure(self):
        if self.ctrl is None:
            self.ctrl = socket.create_connection((self.ip, 55443), timeout=2)
            self.ctrl.settimeout(0.05)

    def _cmd(self, method, params, force=False):
        self._id += 1
        line = (json.dumps({"id": self._id, "method": method, "params": params}) + "\r\n").encode()
        if self.music is not None:
            self.music.sendall(line)
            return
        self._ensure()
        now = time.monotonic()
        if not force and now - self._last < 1.0:
            return
        self._last = now
        self.ctrl.sendall(line)
        try:
            self.ctrl.recv(4096)            # svuota le risposte
        except OSError:
            pass

    def start(self, cfg):
        self._ensure()
        self._cmd("set_power", ["on", "smooth", 200], force=True)
        try:
            me = local_ip()
            srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            srv.bind((me, YEELIGHT_MUSIC_PORT))          # solo sull'interfaccia di rete locale
            srv.listen(1)
            srv.settimeout(3)
            self._cmd("set_music", [1, me, YEELIGHT_MUSIC_PORT], force=True)
            conn, (peer, _) = srv.accept()
            srv.close()
            if peer != self.ip:                            # accetta solo la lampadina, nessun altro
                conn.close()
                raise OSError(t("connessione inattesa"))
            self.music = conn
        except OSError:
            self.music = None

    def power(self, on):
        self._cmd("set_power", ["on" if on else "off", "smooth", 200], force=True)

    def set_color(self, rgb, brightness, extra=None):
        r, g, b = (int(max(0, min(255, c))) for c in rgb)
        self._cmd("set_scene", ["color", (r << 16) | (g << 8) | b, int(max(1, min(100, brightness)))])

    def set_white(self, kelvin, brightness):
        self._cmd("set_scene", ["ct", int(max(1700, min(6500, kelvin))), int(max(1, min(100, brightness)))],
                  force=True)

    def close(self):
        for s in (self.music, self.ctrl):
            if s:
                try:
                    s.close()
                except OSError:
                    pass
        self.music = self.ctrl = None


def discover_yeelight(local_ips):
    out = []
    for ip, hdr in _ssdp("wifi_bulb", 1982, local_ips).items():
        loc = hdr.get("location", "")
        if loc.startswith("yeelight://"):
            host = loc[len("yeelight://"):].split(":")[0]
            out.append({"kind": "yeelight", "ip": host, "name": f"Yeelight {hdr.get('model', '')}".strip()})
    return out


# --------------------------------------------------------------------------- OpenRGB (periferiche del PC)

_ORGB = {"client": None, "addr": None, "lock": threading.RLock()}   # rientrante: start() → _get() → client


def _orgb_client(host: str):
    """Una sola connessione condivisa al server SDK di OpenRGB (porta 6742)."""
    h, _, port = (host or "127.0.0.1").partition(":")
    addr = (h or "127.0.0.1", int(port or 6742))
    with _ORGB["lock"]:
        if _ORGB["client"] is None or _ORGB["addr"] != addr:
            from openrgb import OpenRGBClient
            _ORGB["client"] = OpenRGBClient(addr[0], addr[1], name="OpenAmbient")
            _ORGB["addr"] = addr
        return _ORGB["client"]


class OpenRGBLight(BaseLight):
    """Mouse, tastiere, schede video, ventole, RAM... tramite OpenRGB (server SDK attivo)."""
    linear_output = True
    supports_segments = True

    def __init__(self, cfg):
        self.host = cfg.ip or "127.0.0.1"
        self.name, _, self.zone_name = cfg.light_id.partition("::")   # "dispositivo::zona" = solo quella zona
        self.dev = None
        self.target = None
        self._checked = time.monotonic()

    CHECK_S = 8.0     # ogni quanto si controlla che il dispositivo sia ancora in modalità Direct

    def _watchdog(self):
        """Alcune periferiche (es. tastiere Logitech dopo lo standby, un ricollegamento USB o se G HUB
        riprende il controllo) escono dalla modalità Direct e restano nere: la si rimette da sola."""
        now = time.monotonic()
        if now - self._checked < self.CHECK_S:
            return
        self._checked = now
        try:
            d = self._get()
            d.update()
            if self.mode_name().lower() != "direct":
                self._direct()
        except Exception:  # noqa: BLE001  (dispositivo sparito/riapparso: si cerca di nuovo per nome)
            self.dev = self.target = None
            try:
                _orgb_client(self.host).update()
            except Exception:  # noqa: BLE001
                _ORGB["client"] = None        # connessione persa (OpenRGB riavviato): ci si ricollega
            try:
                self._direct()
            except Exception:  # noqa: BLE001
                pass

    def _get(self):
        if self.dev is None:
            cli = _orgb_client(self.host)
            for d in cli.devices:
                if d.name == self.name:
                    self.dev = d
                    break
            if self.dev is None:
                raise OSError(t("OpenRGB: dispositivo «{name}» non trovato", name=self.name))
            self.target = self.dev
            if self.zone_name:
                for z in self.dev.zones:
                    if z.name == self.zone_name:
                        self.target = z
                        break
        return self.dev

    def _direct(self):
        """Mette il dispositivo in modalità "Direct" (colori dall'esterno) solo se serve, e con la
        luminosità della modalità al massimo: alcuni controller (es. Lian Li Strimer) hanno la
        luminosità di Direct a 0 e, se si rimanda la modalità così, si spengono."""
        d = self._get()
        errors = []
        try:
            d.update()
        except Exception:  # noqa: BLE001
            pass
        if self.mode_name().lower() != "direct":
            try:
                from openrgb.utils import PacketType
                d.comms.send_header(d.id, PacketType.RGBCONTROLLER_SETCUSTOMMODE, 0)
                d.update()
            except Exception as e:  # noqa: BLE001
                errors.append(f"custom mode: {e}")
        try:
            mode = next((m for m in d.modes if str(m.name).lower() == "direct"), None)
            if mode is not None:
                bmin, bmax = getattr(mode, "brightness_min", None), getattr(mode, "brightness_max", None)
                top = max(v for v in (bmin, bmax) if v is not None) if (bmin is not None or bmax is not None) else None
                need_mode = self.mode_name().lower() != "direct"
                need_bri = top is not None and top > 0 and (mode.brightness is None or mode.brightness < top)
                if need_mode or need_bri:
                    if need_bri:
                        mode.brightness = top
                    mode.validate = lambda version: None    # la libreria a volte rifiuta valori validi per OpenRGB 1.0
                    d.set_mode(mode)
        except Exception as e:  # noqa: BLE001
            errors.append(f"direct: {e}")
        self.last_error = "; ".join(errors) or None

    def mode_name(self) -> str:
        try:
            d = self._get()
            return str(d.modes[d.active_mode].name)
        except Exception:  # noqa: BLE001
            return "?"

    def info(self) -> str:
        with _ORGB["lock"]:
            m = self.mode_name()
            try:
                n = len(self.target.leds)
            except Exception:  # noqa: BLE001
                n = -1
        extra = t(" · errore: {e}", e=self.last_error) if getattr(self, "last_error", None) else ""
        hint_ = "" if m.lower() == "direct" else (t(" · non è in modalità Direct: in OpenRGB selezionalo e "
                                                   "scegli Mode → Direct"))
        if n == 0:
            hint_ += (t(" · ATTENZIONE: 0 LED configurati. In OpenRGB scegli la zona (es. «Aura Addressable 1»), "
                      "premi Edit Device / Resize e inserisci il numero di LED, poi riavvia OpenAmbient"))
        return t("modalità OpenRGB «{m}» · {n} LED{extra}{hint}", m=m, n=n, extra=extra, hint=hint_)

    def start(self, cfg):
        self.segment_mode = cfg.segment_mode
        with _ORGB["lock"]:
            self._direct()

    def _colors(self, colors):
        from openrgb.utils import RGBColor
        def rgb(c):
            return RGBColor(*(int(max(0, min(255, v))) for v in c))

        with _ORGB["lock"]:
            self._watchdog()
            self._get()
            t = self.target
            n = max(1, len(t.leds))
            m = len(colors)
            per_led = [rgb(colors[min(m - 1, i * m // n)]) for i in range(n)] if m > 1 else None
            zones = [z for z in getattr(t, "zones", []) if len(z.leds)] if t is self.dev else []
            if len(zones) > 1:
                # alcuni controller (es. Lian Li Strimer) accettano i colori solo zona per zona
                pos = 0
                for z in zones:
                    k = len(z.leds)
                    if per_led is None:
                        z.set_color(rgb(colors[0]), fast=True)
                    else:
                        z.set_colors(per_led[pos:pos + k], fast=True)
                    pos += k
            elif per_led is None:
                t.set_color(rgb(colors[0]), fast=True)
            else:
                t.set_colors(per_led, fast=True)

    def set_color(self, rgb, brightness, extra=None):
        k = max(0.0, min(1.0, brightness / 100.0))
        self._colors([[c * k for c in rgb]])

    def set_segments(self, colors, brightness):
        k = max(0.0, min(1.0, brightness / 100.0))
        self._colors([[c * k for c in col] for col in colors])

    def power(self, on):
        if on:
            with _ORGB["lock"]:
                self._direct()
        else:
            self._colors([[0, 0, 0]])

    def set_white(self, kelvin, brightness):
        self.set_color(kelvin_to_rgb(kelvin), brightness)


def openrgb_devices(host):
    """Ogni dispositivo, più le sue zone separate (es. scheda madre → prese ARGB con le ventole)."""
    cli = _orgb_client(host)
    cli.update()
    out = []
    for d in cli.devices:
        out.append({"light_id": d.name, "name": t("{name} (tutto, {n} LED)", name=d.name, n=len(d.leds)), "color": True})
        if len(d.zones) > 1:
            for z in d.zones:
                if len(z.leds):
                    out.append({"light_id": f"{d.name}::{z.name}", "name": f"   └ {d.name} · {z.name} ({len(z.leds)} LED)",
                                "color": False})   # non selezionata di default: si sceglie il tutto o le zone
    return out


# --------------------------------------------------------------------------- ricerca hub

def discover_hubs(local_ips):
    """Bridge Hue, Nanoleaf e hub IKEA DIRIGERA presenti in rete (da abbinare)."""
    hubs = {}
    try:
        for b in http_json("GET", "https://discovery.meethue.com/", timeout=3) or []:
            ip = b.get("internalipaddress")
            if ip:
                hubs[("hue", ip)] = {"kind": "hue", "ip": ip, "name": "Bridge Hue"}
    except Exception:  # noqa: BLE001
        pass
    for ip, hdr in _ssdp("upnp:rootdevice", 1900, local_ips).items():
        if "hue-bridgeid" in hdr:
            hubs[("hue", ip)] = {"kind": "hue", "ip": ip, "name": "Bridge Hue"}
    for st in ("nanoleaf:nl29", "nanoleaf_aurora:light", "nanoleaf:nl42"):
        for ip, hdr in _ssdp(st, 1900, local_ips, timeout=1.0).items():
            hubs[("nanoleaf", ip)] = {"kind": "nanoleaf", "ip": ip,
                                      "name": hdr.get("nl-devicename", "Nanoleaf")}

    def probe_dirigera(h):
        try:
            with socket.create_connection((h, 8443), timeout=0.3):
                pass
        except OSError:
            return None
        try:
            http_json("GET", f"https://{h}:8443/v1/hub/status", timeout=1)
        except urllib.error.HTTPError as e:
            if e.code == 401:
                return {"kind": "dirigera", "ip": h, "name": t("Hub IKEA DIRIGERA")}
        except Exception:  # noqa: BLE001
            return None
        return None

    hosts = [h for ip in local_ips for h in _subnet(ip) if h != ip]
    with ThreadPoolExecutor(64) as ex:
        for r in ex.map(probe_dirigera, hosts):
            if r:
                hubs[("dirigera", r["ip"])] = r
    return list(hubs.values())


def discover_direct(local_ips):
    """Luci senza abbinamento: LIFX, Yeelight, WLED."""
    out = []
    for fn in (discover_lifx, discover_yeelight, discover_wled):
        try:
            out += fn(local_ips)
        except Exception:  # noqa: BLE001
            pass
    return out


def make(cfg):
    if cfg.kind == "lotus":
        import bluelights
        return bluelights.LotusLight(cfg)
    if cfg.kind == "goveeble":
        import bluelights
        return bluelights.GoveeBleLight(cfg)
    return {"hue": HueLight, "dirigera": DirigeraLight, "nanoleaf": NanoleafLight, "ha": HALight,
            "wled": WLEDLight, "lifx": LIFXLight, "yeelight": YeelightLight,
            "openrgb": OpenRGBLight}[cfg.kind](cfg)


def list_hub_lights(kind, ip, token, url=""):
    if kind == "hue":
        return hue_lights(ip, token)
    if kind == "dirigera":
        return dirigera_lights(ip, token)
    if kind == "nanoleaf":
        return nanoleaf_info(ip, token)
    if kind == "ha":
        return ha_lights(url, token)
    if kind == "openrgb":
        return openrgb_devices(ip)
    if kind in PC_KINDS:
        import pcsdk
        return pcsdk.list_devices(kind)
    if kind in BLE_KINDS:
        import bluelights
        return bluelights.scan(kind=kind)
    return []


# --------------------------------------------------------------------------- OpenRGB: stato e avvio

OPENRGB_PORT = 6742


def openrgb_running(host: str = "127.0.0.1", port: int = OPENRGB_PORT, timeout: float = 0.25) -> bool:
    """True se il server SDK di OpenRGB risponde (OpenRGB aperto e «Start Server» attivo)."""
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def find_openrgb(saved: str = "") -> str:
    """Percorso di OpenRGB su questo computer ("" se non trovato)."""
    import sys
    cands = [saved] if saved else []
    if sys.platform == "win32":
        for env in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
            base = os.environ.get(env)
            if base:
                cands += [os.path.join(base, "OpenRGB", "OpenRGB.exe"),
                          os.path.join(base, "Programs", "OpenRGB", "OpenRGB.exe")]
        try:
            import winreg
            for root in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
                for sub in (r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\OpenRGB",
                            r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\OpenRGB"):
                    try:
                        with winreg.OpenKey(root, sub) as k:
                            loc = winreg.QueryValueEx(k, "InstallLocation")[0]
                            cands.append(os.path.join(loc, "OpenRGB.exe"))
                    except OSError:
                        pass
        except ImportError:
            pass
    elif sys.platform == "darwin":
        cands += ["/Applications/OpenRGB.app", os.path.expanduser("~/Applications/OpenRGB.app")]
    for c in cands:
        if c and os.path.exists(c):
            return c
    return ""


def launch_openrgb(path: str) -> None:
    """Apre OpenRGB ridotto a icona e con il server SDK già acceso (opzioni ufficiali da riga di comando)."""
    import subprocess
    import sys
    args = ["--server", "--startminimized"]
    if path.endswith(".app"):
        subprocess.Popen(["open", "-g", "-a", path, "--args", *args])
    else:
        flags = 0x00000008 if sys.platform == "win32" else 0          # DETACHED_PROCESS
        subprocess.Popen([path, *args], cwd=os.path.dirname(path) or None, creationflags=flags, close_fds=True)
