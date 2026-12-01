"""OpenAmbient - avviso di nuova versione disponibile.

Sicurezza, by design:
- legge SOLO il numero dell'ultima Release pubblica su GitHub (HTTPS, certificato verificato, nessun token);
- non scarica né esegue nulla: l'utente aggiorna a mano dalla pagina ufficiale delle Release;
- il link che si apre è fisso nel codice, mai preso dalla risposta del server;
- non invia dati dell'utente; il controllo si può disattivare nelle impostazioni.
"""
from __future__ import annotations

import json
import re
import ssl
import urllib.request

REPO = "zorkobabin/OpenAmbient"
API_URL = f"https://api.github.com/repos/{REPO}/releases/latest"
RELEASES_URL = f"https://github.com/{REPO}/releases/latest"   # unico link che l'app apre

_VER = re.compile(r"^v?(\d{1,4})(?:\.(\d{1,4}))?(?:\.(\d{1,4}))?$")


def parse_version(text: str) -> tuple[int, int, int] | None:
    """'v1.7' / '1.7.2' → (1, 7, 0) / (1, 7, 2). Qualsiasi altra cosa → None (ignorata)."""
    m = _VER.match((text or "").strip())
    if not m:
        return None
    return tuple(int(g or 0) for g in m.groups())  # type: ignore[return-value]


def latest_version(timeout: float = 5.0) -> str | None:
    """Numero dell'ultima Release (es. '1.7'), oppure None se non raggiungibile / risposta non valida."""
    req = urllib.request.Request(API_URL, headers={"Accept": "application/vnd.github+json",
                                                   "User-Agent": "OpenAmbient-update-check"})
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ssl.create_default_context()) as r:
            raw = r.read(256 * 1024)                    # la risposta è piccola: oltre è sospetta
        doc = json.loads(raw.decode("utf-8"))
    except Exception:  # noqa: BLE001  (offline, rate limit, GitHub giù…: semplicemente nessun avviso)
        return None
    if not isinstance(doc, dict) or doc.get("draft") or doc.get("prerelease"):
        return None
    tag = doc.get("tag_name")
    ver = parse_version(tag) if isinstance(tag, str) else None
    return ".".join(str(n) for n in ver).removesuffix(".0") if ver else None


def newer_than(current: str, timeout: float = 5.0) -> str | None:
    """Restituisce la versione più nuova disponibile, oppure None se sei già aggiornato."""
    cur = parse_version(current)
    latest = latest_version(timeout)
    lat = parse_version(latest) if latest else None
    if cur and lat and lat > cur:
        return latest
    return None
