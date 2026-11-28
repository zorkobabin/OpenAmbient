"""OpenAmbient - strisce LED Bluetooth della famiglia «Lotus Lantern» / ELK-BLEDOM.

Sono i controller economici venduti con le app Lotus Lantern, LotusLamp X, duoCo Strip e simili
(il nome Bluetooth inizia di solito con ELK-BLEDOM, ELK-BLE, MELK, LEDBLE…). Si comandano in Bluetooth
Low Energy con pacchetti di 9 byte:  7e 00 <comando> … ef

- accensione   7e 00 04 f0 00 01 ff 00 ef     spegnimento 7e 00 04 00 00 00 ff 00 ef
- colore       7e 00 05 03 RR GG BB 00 ef
- luminosità   7e 00 01 LL 00 00 00 00 ef     (LL = 0-100)

Limiti: il controller accetta una sola connessione (chiudi l'app sul telefono) e il Bluetooth è più lento del
Wi-Fi: OpenAmbient invia al massimo ~15 colori al secondo e solo l'ultimo colore, senza accumulare ritardo.
"""
from __future__ import annotations

import asyncio
import threading
import time

NAME_PREFIXES = ("ELK-", "ELK~", "BLEDOM", "MELK", "LEDBLE", "LED LIGHT STRIP", "XSL-", "LEDNETWF", "LOTUS")
WRITE_UUIDS = ["0000fff3-0000-1000-8000-00805f9b34fb", "0000ffe1-0000-1000-8000-00805f9b34fb",
               "0000ffd9-0000-1000-8000-00805f9b34fb", "0000ffe9-0000-1000-8000-00805f9b34fb",
               "0000ff01-0000-1000-8000-00805f9b34fb"]
MIN_INTERVAL = 1 / 15          # massimo ~15 comandi al secondo


def cmd_power(on: bool) -> bytes:
    return bytes.fromhex("7e0004f00001ff00ef" if on else "7e0004000000ff00ef")


def cmd_color(r: int, g: int, b: int) -> bytes:
    return bytes([0x7E, 0x00, 0x05, 0x03, r & 255, g & 255, b & 255, 0x00, 0xEF])


def cmd_brightness(level: int) -> bytes:
    return bytes([0x7E, 0x00, 0x01, max(0, min(100, int(level))), 0x00, 0x00, 0x00, 0x00, 0xEF])


def is_strip_name(name: str) -> bool:
    return bool(name) and name.upper().startswith(NAME_PREFIXES)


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


def scan(timeout: float = 6.0) -> list[dict]:
    """Strisce Lotus Lantern / ELK-BLEDOM vicine (serve il Bluetooth del computer acceso)."""
    from bleak import BleakScanner

    async def go():
        devs = await BleakScanner.discover(timeout=timeout)
        out = []
        for d in devs:
            if is_strip_name(d.name or ""):
                out.append({"light_id": d.address, "name": f"{d.name} ({d.address[-5:]})", "color": True})
        return out
    return _Loop.run(go(), timeout + 10)


# --------------------------------------------------------------------------- la luce

class LotusLight:
    linear_output = True          # LED "grezzi": l'app applica la correzione colore
    supports_segments = False
    segment_mode = False

    def __init__(self, cfg):
        self.address = cfg.light_id or cfg.ip
        self.client = None
        self.char = None
        self.error = None
        self._want = None             # ultimo pacchetto da inviare
        self._power = None
        self._closing = False
        self._wake = None
        self._task = asyncio.run_coroutine_threadsafe(self._writer(), _Loop.get())

    # ---- collegamento
    async def _connect(self):
        from bleak import BleakClient, BleakScanner
        dev = await BleakScanner.find_device_by_address(self.address, timeout=8.0)
        if dev is None:
            raise OSError("striscia Bluetooth non trovata: è accesa e vicina? chiudi l'app sul telefono")
        client = BleakClient(dev)
        await client.connect(timeout=10.0)
        char = None
        for uuid in WRITE_UUIDS:
            char = client.services.get_characteristic(uuid)
            if char is not None:
                break
        if char is None:           # ripiego: la prima caratteristica scrivibile
            for svc in client.services:
                for c in svc.characteristics:
                    if "write-without-response" in c.properties or "write" in c.properties:
                        char = c
                        break
                if char is not None:
                    break
        if char is None:
            await client.disconnect()
            raise OSError("modello di striscia non supportato (nessun canale di comando)")
        self.client, self.char = client, char
        await self._write(cmd_power(True))
        await self._write(cmd_brightness(100))

    async def _write(self, data: bytes):
        resp = "write-without-response" not in self.char.properties
        await self.client.write_gatt_char(self.char, data, response=resp)

    async def _writer(self):
        self._wake = asyncio.Event()
        sent = None
        while not self._closing:
            try:
                if self.client is None or not self.client.is_connected:
                    self.client = None
                    await self._connect()
                    sent = None
                    self.error = None
                if self._power is not None:
                    await self._write(cmd_power(self._power))
                    self._power = None
                want = self._want
                if want is not None and want != sent:
                    await self._write(want)
                    sent = want
                    await asyncio.sleep(MIN_INTERVAL)
                    continue
                self._wake.clear()
                try:
                    await asyncio.wait_for(self._wake.wait(), 1.0)
                except asyncio.TimeoutError:
                    pass
            except Exception as e:  # noqa: BLE001  (scollegata/spenta: riprova tra poco)
                self.error = str(e)
                self.client = None
                await asyncio.sleep(5.0)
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
        self._want = cmd_color(r, g, b)
        self._kick()

    def set_white(self, kelvin, brightness):
        # bianco simulato con i LED RGB (caldo ↔ freddo)
        t = max(0.0, min(1.0, (kelvin - 2200) / (6500 - 2200)))
        rgb = (255, int(170 + 80 * t), int(90 + 160 * t))
        self.set_color(rgb, brightness)

    def info(self):
        return f"Bluetooth {self.address}" + (f" · {self.error}" if self.error else "")

    def stop(self):
        pass

    def close(self):
        self._closing = True
        self._kick()
        end = time.monotonic() + 2.0
        while not self._task.done() and time.monotonic() < end:
            time.sleep(0.05)
