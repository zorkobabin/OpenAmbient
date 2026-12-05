"""OpenAmbient - luci Bluetooth: strisce «Lotus Lantern» / ELK-BLEDOM e lampadine/strisce Govee.

Sono i controller economici venduti con le app Lotus Lantern, LotusLamp X, duoCo Strip e simili
(il nome Bluetooth inizia di solito con ELK-BLEDOM, ELK-BLE, MELK, LEDBLE…). Si comandano in Bluetooth
Low Energy con pacchetti di 9 byte:  7e 00 <comando> … ef

- accensione   7e 04 04 01 00 01 ff 00 ef     spegnimento 7e 04 04 00 00 00 ff 00 ef
- colore       7e 07 05 03 RR GG BB 10 ef
- luminosità   7e 04 01 LL 00 ff ff 00 ef     (LL = 0-100)
(byte come quelli inviati dall'app ufficiale; scrittura «con risposta» come fa l'app)

Limiti: il controller accetta una sola connessione (chiudi l'app sul telefono) e il Bluetooth è più lento del
Wi-Fi: OpenAmbient invia al massimo ~15 colori al secondo e solo l'ultimo colore, senza accumulare ritardo.
"""
from __future__ import annotations

import asyncio
import threading
import time

from i18n import t

NAME_PREFIXES = ("ELK-", "ELK~", "BLEDOM", "BLEDOB", "BLED", "MELK", "LEDBLE", "LED LIGHT STRIP", "XSL-",
                 "LEDNETWF", "LOTUS")
STRIP_SERVICES = ("0000fff0", "0000ffe0", "0000ffd0", "0000ffd5")   # servizi tipici di questi controller
WRITE_UUIDS = ["0000fff3-0000-1000-8000-00805f9b34fb", "0000ffe1-0000-1000-8000-00805f9b34fb",
               "0000ffd9-0000-1000-8000-00805f9b34fb", "0000ffe9-0000-1000-8000-00805f9b34fb",
               "0000ff01-0000-1000-8000-00805f9b34fb"]
MIN_INTERVAL = 1 / 15          # massimo ~15 comandi al secondo


def cmd_power(on: bool) -> bytes:
    v = 1 if on else 0
    return bytes([0x7E, 0x04, 0x04, v, 0x00, v, 0xFF, 0x00, 0xEF])


def cmd_color(r: int, g: int, b: int) -> bytes:
    return bytes([0x7E, 0x07, 0x05, 0x03, r & 255, g & 255, b & 255, 0x10, 0xEF])


def cmd_brightness(level: int) -> bytes:
    return bytes([0x7E, 0x04, 0x01, max(0, min(100, int(level))), 0x00, 0xFF, 0xFF, 0x00, 0xEF])


# --------------------------------------------------------------------------- Govee (Bluetooth)
# Protocollo Bluetooth Govee in chiaro (documentato dalla community: govee_btled, homebridge-govee,
# govee-homeassistant). Pacchetti da 20 byte: 33 <comando> <dati…> 00… <XOR dei primi 19 byte>.
#   accensione  33 01 01 / 33 01 00      luminosità 33 04 <0-255>
#   colore      33 05 02 RR GG BB        (modelli a segmenti: 33 05 15 01 RR GG BB 00 00 00 00 00 FF 7F)
#   «sei lì?»   AA 01                     (il dispositivo lo usa per sapere che la connessione è viva)
# I modelli più recenti usano una versione cifrata del protocollo: OpenAmbient li riconosce e lo segnala.
GOVEE_WRITE_UUID = "00010203-0405-0607-0809-0a0b0c0d2b11"
GOVEE_VERSION_UUID = "00010203-0405-0607-0809-0a0b0c0d2b12"
GOVEE_SERVICE = "00010203-0405-0607-0809-0a0b0c0d1910"
GOVEE_NAME_PREFIXES = ("IHOMENT_", "GOVEE_", "GBK_", "MINGER_")
GOVEE_SEGMENTED = {"H6053", "H6056", "H6072", "H6102", "H6199"}   # usano il comando colore «15 01»
GOVEE_KEEPALIVE_S = 2.0


def govee_frame(*data: int) -> bytes:
    body = bytes(data)[:19].ljust(19, b"\x00")
    xor = 0
    for byte in body:
        xor ^= byte
    return body + bytes([xor])


def govee_power(on: bool) -> bytes:
    return govee_frame(0x33, 0x01, 1 if on else 0)


def govee_brightness(level255: int) -> bytes:
    return govee_frame(0x33, 0x04, max(0, min(255, int(level255))))


# varianti del comando colore: ogni famiglia di modelli Govee ne capisce una
GOVEE_COLOR_VARIANTS = {"02": "A", "0d": "B", "1501": "C"}


def govee_color(r: int, g: int, b: int, segmented: bool = False, variant: str = "") -> bytes:
    r, g, b = r & 255, g & 255, b & 255
    variant = variant or ("1501" if segmented else "02")
    if variant == "1501":
        return govee_frame(0x33, 0x05, 0x15, 0x01, r, g, b, 0, 0, 0, 0, 0, 0xFF, 0x7F)
    if variant == "0d":
        return govee_frame(0x33, 0x05, 0x0D, r, g, b)
    return govee_frame(0x33, 0x05, 0x02, r, g, b)


GOVEE_KEEPALIVE = govee_frame(0xAA, 0x01)


def govee_model(name: str) -> str:
    """'ihoment_H6008_1A2B' → 'H6008' (stringa vuota se il nome non lo contiene)."""
    import re
    m = re.search(r"(?<![A-Z0-9])(H[0-9][0-9A-Z]{3})(?![A-Z0-9])", (name or "").upper())
    return m.group(1) if m else ""


def looks_like_govee(name: str, services=()) -> bool:
    n = (name or "").upper()
    return n.startswith(GOVEE_NAME_PREFIXES) or any(str(u).lower() == GOVEE_SERVICE for u in services or ())


def is_strip_name(name: str) -> bool:
    n = (name or "").upper()
    return bool(n) and (n.startswith(NAME_PREFIXES) or "BLEDO" in n)


def looks_like_strip(name: str, services=()) -> bool:
    """Riconosce la striscia dal nome o, se il nome è sconosciuto, dal servizio Bluetooth che pubblica."""
    return is_strip_name(name) or any(str(u).lower().startswith(STRIP_SERVICES) for u in services or ())


# --------------------------------------------------------------------------- ciclo asyncio condiviso

class _Loop:
    """Un unico thread con il ciclo asyncio per tutte le strisce Bluetooth."""
    _loop = None
    _lock = threading.Lock()

    @classmethod
    def get(cls):
        with cls._lock:
            if cls._loop is None:
                cls._loop = asyncio.new_event_loop()
                threading.Thread(target=cls._loop.run_forever, daemon=True, name="ble").start()
            return cls._loop

    @classmethod
    def run(cls, coro, timeout=None):
        return asyncio.run_coroutine_threadsafe(coro, cls.get()).result(timeout)


async def _connect_retry(dev, attempts: int = 3, timeout: float = 20.0):
    """Con segnale debole il primo collegamento fallisce spesso: riprova qualche volta."""
    from bleak import BleakClient
    for i in range(attempts):
        client = BleakClient(dev)
        try:
            await client.connect(timeout=timeout)
            return client
        except Exception:  # noqa: BLE001
            try:
                await client.disconnect()
            except Exception:  # noqa: BLE001
                pass
            await asyncio.sleep(1.5 + i)
    return None


def scan(timeout: float = 6.0, kind: str = "lotus") -> list[dict]:
    """Luci Bluetooth vicine: strisce Lotus Lantern / ELK-BLEDOM (kind «lotus») oppure Govee («goveeble»).
    Serve il Bluetooth del computer acceso."""
    from bleak import BleakScanner
    match = looks_like_govee if kind == "goveeble" else looks_like_strip

    async def go():
        devs = await BleakScanner.discover(timeout=timeout, return_adv=True)
        out = []
        for d, adv in devs.values():
            name = d.name or adv.local_name or ""
            if match(name, adv.service_uuids):
                label = (f"Govee {govee_model(name)}".strip() if kind == "goveeble" else name) or "LED BLE"
                out.append({"light_id": d.address, "name": f"{label} ({d.address[-5:]})", "color": True})
        return out
    return _Loop.run(go(), timeout + 10)


# --------------------------------------------------------------------------- la luce

_FOUND: dict[str, object] = {}      # indirizzo → dispositivo Bluetooth già trovato (salta la ricerca di ~10 s)

class LotusLight:
    linear_output = True          # LED "grezzi": l'app applica la correzione colore
    supports_segments = False
    segment_mode = False

    def __init__(self, cfg):
        self.address = cfg.light_id or cfg.ip
        self.name = cfg.name or ""
        self.client = None
        self._ble_dev = None          # dispositivo trovato alla prima ricerca: i ricollegamenti sono più rapidi
        self._ready = threading.Event()
        self._sent = None
        self.char = None
        self.error = None
        self._want = None             # ultimo pacchetto da inviare
        self._power = None
        self._closing = False
        self._wake = None
        self._task = asyncio.run_coroutine_threadsafe(self._writer(), _Loop.get())

    # ---- pacchetti (le sottoclassi li ridefiniscono)
    def _f_power(self, on):
        return cmd_power(on)

    def _f_color(self, r, g, b):
        return cmd_color(r, g, b)

    def _f_full_brightness(self):
        return cmd_brightness(100)

    _keepalive = None                 # pacchetto da ripetere quando non c'è nulla da inviare (Govee)
    _not_found = "striscia Bluetooth non trovata: è accesa e vicina? chiudi l'app sul telefono"

    def _check_found(self, ble_dev):
        if "ELK-*" in (ble_dev.name or ""):
            raise OSError(t("questo modello usa comandi cifrati, non ancora supportato"))

    async def _pick_char(self, client):
        for uuid in WRITE_UUIDS:
            char = client.services.get_characteristic(uuid)
            if char is not None:
                return char
        for svc in client.services:          # ripiego: la prima caratteristica scrivibile
            for c in svc.characteristics:
                if "write-without-response" in c.properties or "write" in c.properties:
                    return c
        return None

    # ---- collegamento
    async def _connect(self):
        from bleak import BleakClient, BleakScanner
        if self._ble_dev is None:
            self._ble_dev = _FOUND.get(self.address.upper())
        if self._ble_dev is None:
            # una breve ricerca aggiorna anche la cache Bluetooth di Windows
            self._ble_dev = await BleakScanner.find_device_by_address(self.address, timeout=10.0)
            if self._ble_dev is None:
                raise OSError(t(self._not_found))
            self._check_found(self._ble_dev)
            _FOUND[self.address.upper()] = self._ble_dev
        client = await _connect_retry(self._ble_dev)
        if client is None:
            self._ble_dev = None          # al prossimo tentativo cerca di nuovo
            _FOUND.pop(self.address.upper(), None)
            raise OSError(t("collegamento Bluetooth non riuscito: segnale debole? avvicina la striscia al PC"))
        await asyncio.sleep(0.5)          # come l'app: piccola pausa prima dei comandi
        try:
            char = await self._pick_char(client)
        except Exception:
            await client.disconnect()
            raise
        if char is None:
            await client.disconnect()
            raise OSError(t("modello di striscia non supportato (nessun canale di comando)"))
        self.client, self.char = client, char
        await self._write(self._f_power(True))
        await asyncio.sleep(0.05)
        await self._write(self._f_full_brightness())
        await asyncio.sleep(0.05)
        self._ready.set()

    fast_colors = False              # True: i colori partono senza attendere la conferma (più reattivo)

    async def _write(self, data: bytes, fast: bool = False):
        # come l'app ufficiale: scrittura con conferma se il canale la supporta (più affidabile).
        # I colori, che cambiano di continuo, possono partire senza conferma: si risparmia un viaggio
        # di andata e ritorno per ogni colore e, se uno va perso, il successivo arriva comunque.
        props = self.char.properties
        resp = "write" in props and not (fast and "write-without-response" in props)
        await self.client.write_gatt_char(self.char, data, response=resp)

    async def _writer(self):
        self._wake = asyncio.Event()
        sent = None
        while not self._closing:
            try:
                if self.client is None or not self.client.is_connected:
                    self.client = None
                    self._ready.clear()
                    await self._connect()
                    sent = None
                    self.error = None
                if self._power is not None:
                    await self._write(self._f_power(self._power))
                    self._power = None
                want = self._want
                if want is not None and want != sent:
                    await self._write(want, fast=self.fast_colors)
                    sent = self._sent = want
                    await asyncio.sleep(MIN_INTERVAL)
                    continue
                self._wake.clear()
                try:
                    await asyncio.wait_for(self._wake.wait(), 1.0)
                except asyncio.TimeoutError:
                    if self._keepalive is not None:      # Govee: la connessione resta viva
                        await self._write(self._keepalive, fast=self.fast_colors)
                    if self.fast_colors and want is not None:
                        await self._write(want)          # ogni tanto il colore attuale con conferma
                        sent = self._sent = want
            except Exception as e:  # noqa: BLE001  (scollegata/spenta: riprova tra poco)
                self.error = str(e) or type(e).__name__
                try:
                    if self.client is not None:
                        await self.client.disconnect()
                except Exception:  # noqa: BLE001
                    pass
                self.client = None
                await asyncio.sleep(2.0)
        if self.client is not None:
            try:
                await self.client.disconnect()
            except Exception:  # noqa: BLE001
                pass

    def _kick(self):
        loop = _Loop.get()
        if self._wake is not None:
            loop.call_soon_threadsafe(self._wake.set)

    # ---- interfaccia comune alle altre luci
    def start(self, cfg):
        self.power(True)

    def power(self, on):
        self._power = bool(on)
        self._kick()

    def set_color(self, rgb, brightness, extra=None):
        k = max(0.0, min(1.0, brightness / 100.0))
        r, g, b = (int(max(0, min(255, c * k))) for c in rgb)
        self._want = self._f_color(r, g, b)
        self._kick()

    def set_white(self, kelvin, brightness):
        # bianco simulato con i LED RGB (caldo ↔ freddo)
        t = max(0.0, min(1.0, (kelvin - 2200) / (6500 - 2200)))
        rgb = (255, int(170 + 80 * t), int(90 + 160 * t))
        self.set_color(rgb, brightness)

    def wait_ready(self, timeout: float = 25.0) -> bool:
        """Aspetta il collegamento Bluetooth (serve per TEST e luce fissa, che durano pochi secondi)."""
        return self._ready.wait(timeout)

    def flush(self, timeout: float = 3.0) -> None:
        """Aspetta che l'ultimo colore sia stato inviato."""
        end = time.monotonic() + timeout
        while ((self._want is not None and self._sent != self._want) or self._power is not None) \
                and time.monotonic() < end:
            time.sleep(0.05)

    def info(self):
        return f"Bluetooth {self.address}" + (f" · {self.error}" if self.error else "")

    def stop(self):
        pass

    def close(self):
        if self._ready.is_set():
            self.flush()
        self._closing = True
        self._kick()
        end = time.monotonic() + 2.0
        while not self._task.done() and time.monotonic() < end:
            time.sleep(0.05)


class GoveeBleLight(LotusLight):
    """Lampadine e strisce Govee via Bluetooth: per i modelli senza «LAN Control» nell'app Govee Home.
    Il keep-alive ogni ~1 s (quando non cambiano colore) evita che la luce chiuda la connessione."""
    _keepalive = GOVEE_KEEPALIVE
    fast_colors = True
    _not_found = "luce Govee non trovata via Bluetooth: è accesa e vicina al PC? chiudi l'app Govee sul telefono"

    def __init__(self, cfg):
        self.segmented = govee_model(cfg.name or "") in GOVEE_SEGMENTED
        self.variant = getattr(cfg, "ble_color", "") or ""      # "" = automatico dal modello
        super().__init__(cfg)

    def _f_power(self, on):
        return govee_power(on)

    def _f_color(self, r, g, b):
        return govee_color(r, g, b, self.segmented, self.variant)

    def _f_full_brightness(self):
        return govee_brightness(255)            # intensità applicata scalando i colori, come per le altre luci

    def _check_found(self, ble_dev):
        model = govee_model(ble_dev.name or "")
        if model:
            self.segmented = model in GOVEE_SEGMENTED

    async def _pick_char(self, client):
        char = client.services.get_characteristic(GOVEE_WRITE_UUID)
        if char is None:
            raise OSError(t("questo dispositivo Govee non espone il canale di comando Bluetooth"))
        ver = client.services.get_characteristic(GOVEE_VERSION_UUID)
        if ver is not None and "read" in ver.properties:
            try:
                data = await client.read_gatt_char(ver)
            except Exception:  # noqa: BLE001  (lettura facoltativa)
                data = b""
            if len(data) > 1 and data[1] >= 2:
                raise OSError(t("questo modello Govee usa il Bluetooth cifrato, non ancora supportato da OpenAmbient"))
        return char


# --------------------------------------------------------------------------- diagnostica

def diagnose(addresses: list[str]) -> str:
    """Rapporto dettagliato sulle strisce Bluetooth: cosa si vede, cosa espone e se accetta i comandi.
    Durante la prova la striscia lampeggia rosso → verde → blu."""
    try:
        import bleak
        from bleak import BleakClient, BleakScanner
    except ImportError as e:
        return f"  bleak: MANCA ({e}) → riavvia avvia.bat"
    try:
        from importlib.metadata import version
        ver = version("bleak")
    except Exception:  # noqa: BLE001
        ver = "?"
    out = [f"  bleak {ver}"]

    async def go():
        try:
            devs = await BleakScanner.discover(timeout=8.0, return_adv=True)
        except Exception as e:  # noqa: BLE001
            out.append(f"  ricerca Bluetooth fallita: {e!r} (Bluetooth del PC acceso?)")
            return
        wanted = {a.upper() for a in addresses}
        strips = [(d, adv) for d, adv in devs.values()
                  if looks_like_strip(d.name or adv.local_name or "", adv.service_uuids)
                  or d.address.upper() in wanted]
        out.append(f"  dispositivi Bluetooth visti: {len(devs)} · strisce riconosciute: {len(strips)}")
        for d, adv in sorted(devs.values(), key=lambda x: -(x[1].rssi or -999)):
            mark = "★" if (d, adv) in strips else " "
            out.append(f"   {mark} {d.name or adv.local_name or '(senza nome)'} · {d.address} · {adv.rssi} dBm"
                       f" · servizi {[u[4:8] for u in adv.service_uuids]}")
        for addr in addresses:
            out.append(f"\n  Prova su {addr}:")
            dev = next((d for d, _ in devs.values() if d.address.upper() == addr.upper()), None)
            if dev is None:
                out.append("   non trovata nella ricerca (spenta, lontana o collegata al telefono)")
                continue
            rssi = next((a.rssi for d, a in devs.values() if d.address.upper() == addr.upper()), None)
            if rssi is not None and rssi < -85:
                out.append(f"   ATTENZIONE: segnale molto debole ({rssi} dBm). Avvicina la striscia al PC "
                           "(entro 2-3 m, senza muri) o usa una chiavetta Bluetooth USB con prolunga.")
            client = await _connect_retry(dev)
            try:
                if client is None:
                    raise TimeoutError("3 tentativi falliti")
                out.append("   collegata")
                await asyncio.sleep(0.5)
                writable = []
                for svc in client.services:
                    for c in svc.characteristics:
                        out.append(f"   {svc.uuid[4:8]} / {c.uuid} · {','.join(c.properties)}")
                        if "write" in c.properties or "write-without-response" in c.properties:
                            writable.append(c)
                for c in writable:
                    for resp in ([True] if "write" in c.properties else []) + \
                                ([False] if "write-without-response" in c.properties else []):
                        try:
                            for frame in (cmd_power(True), cmd_color(255, 0, 0)):
                                await client.write_gatt_char(c, frame, response=resp)
                                await asyncio.sleep(0.6)
                            out.append(f"   scrittura OK su {c.uuid[4:8]} (conferma={resp}) → ROSSO inviato")
                        except Exception as e:  # noqa: BLE001
                            out.append(f"   scrittura FALLITA su {c.uuid[4:8]} (conferma={resp}): {e!r}")
                ch = next((client.services.get_characteristic(u) for u in WRITE_UUIDS
                           if client.services.get_characteristic(u) is not None), None)
                if ch is not None:
                    for frame in (cmd_color(0, 255, 0), cmd_color(0, 0, 255)):
                        await client.write_gatt_char(ch, frame, response="write" in ch.properties)
                        await asyncio.sleep(0.8)
                    out.append(f"   canale usato da OpenAmbient: {ch.uuid[4:8]} → VERDE e BLU inviati")
                else:
                    out.append("   nessun canale noto (fff3/ffe1/ffd9/ffe9/ff01): modello diverso")
            except Exception as e:  # noqa: BLE001
                out.append(f"   collegamento fallito: {e!r}")
            finally:
                try:
                    await client.disconnect()
                except Exception:  # noqa: BLE001
                    pass
    try:
        _Loop.run(go(), 150)
    except Exception as e:  # noqa: BLE001
        out.append(f"  errore: {e!r}")
    return "\n".join(out)


def diagnose_govee(addresses: list[str]) -> str:
    """Luci Govee Bluetooth: si vedono? espongono il canale Govee? protocollo in chiaro o cifrato?
    Durante la prova la luce lampeggia rosso → verde → blu."""
    try:
        from bleak import BleakScanner
    except ImportError as e:
        return f"  bleak: MANCA ({e})"
    out = []

    async def go():
        try:
            devs = await BleakScanner.discover(timeout=8.0, return_adv=True)
        except Exception as e:  # noqa: BLE001
            out.append(f"  ricerca Bluetooth fallita: {e!r} (Bluetooth del PC acceso?)")
            return
        gov = [(d, a) for d, a in devs.values() if looks_like_govee(d.name or a.local_name or "", a.service_uuids)]
        out.append(f"  dispositivi Govee visti: {len(gov)}")
        for d, a in gov:
            out.append(f"   {d.name or a.local_name or '(senza nome)'} · {d.address} · {a.rssi} dBm")
        for addr in addresses:
            out.append(f"\n  Prova su {addr}:")
            hit = next(((d, a) for d, a in devs.values() if d.address.upper() == addr.upper()), None)
            if hit is None:
                out.append("   non trovata (spenta, lontana, o collegata all'app Govee sul telefono)")
                continue
            dev, adv = hit
            if adv.rssi is not None and adv.rssi < -85:
                out.append(f"   ATTENZIONE: segnale molto debole ({adv.rssi} dBm): avvicina la luce al PC")
            client = await _connect_retry(dev)
            try:
                if client is None:
                    raise TimeoutError("3 tentativi falliti")
                out.append(f"   collegata · modello {govee_model(dev.name or adv.local_name or '') or '?'}")
                char = client.services.get_characteristic(GOVEE_WRITE_UUID)
                if char is None:
                    out.append("   canale Govee 2b11 ASSENTE: dispositivo non compatibile")
                    continue
                ver = client.services.get_characteristic(GOVEE_VERSION_UUID)
                if ver is not None and "read" in ver.properties:
                    data = await client.read_gatt_char(ver)
                    out.append(f"   versione protocollo: {data.hex() or '?'}"
                               + (" → CIFRATO, non supportato" if len(data) > 1 and data[1] >= 2 else " → in chiaro"))
                resp = "write" in char.properties
                for frame in (govee_power(True), govee_brightness(255)):
                    await client.write_gatt_char(char, frame, response=resp)
                    await asyncio.sleep(0.4)
                # ogni variante del comando colore manda un colore diverso: quello che vedi indica la variante
                for variant, rgb, name in (("02", (255, 0, 0), "ROSSO"), ("0d", (0, 255, 0), "VERDE"),
                                           ("1501", (0, 0, 255), "BLU")):
                    await client.write_gatt_char(char, govee_color(*rgb, variant=variant), response=resp)
                    out.append(f"   variante {GOVEE_COLOR_VARIANTS[variant]} → {name}")
                    await asyncio.sleep(2.5)
                out.append("   Il colore rimasto sulla luce indica la variante giusta (ROSSO = A, VERDE = B, BLU = C): "
                           "sceglila nelle impostazioni avanzate della luce, «Comando colore».")
            except Exception as e:  # noqa: BLE001
                out.append(f"   prova fallita: {e!r}")
            finally:
                try:
                    if client is not None:
                        await client.disconnect()
                except Exception:  # noqa: BLE001
                    pass
    try:
        _Loop.run(go(), 120)
    except Exception as e:  # noqa: BLE001
        out.append(f"  errore: {e!r}")
    return "\n".join(out)
