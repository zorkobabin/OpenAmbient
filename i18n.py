"""OpenAmbient - lingue dell'interfaccia (italiano / English).

Il testo nel codice è in italiano; t() lo restituisce tradotto quando la lingua attiva è l'inglese.
Per aggiungere una lingua basta un altro dizionario come EN e una voce in LANGS.
"""
from __future__ import annotations

import locale

LANGS = {"it": "Italiano", "en": "English"}
LANG = "it"


def detect() -> str:
    """Lingua del sistema: italiano se Windows è in italiano, altrimenti inglese."""
    code = ""
    try:
        import ctypes
        lcid = ctypes.windll.kernel32.GetUserDefaultUILanguage()
        code = locale.windows_locale.get(lcid, "")
    except Exception:  # noqa: BLE001
        try:
            code = locale.getlocale()[0] or ""
        except Exception:  # noqa: BLE001
            code = ""
        if not code:
            import os
            import subprocess
            import sys
            code = os.environ.get("LANG", "")
            if sys.platform == "darwin":
                try:                                    # lingua scelta nelle Impostazioni di Sistema
                    out = subprocess.run(["defaults", "read", "-g", "AppleLanguages"], capture_output=True,
                                         text=True, timeout=2).stdout
                    code = out.replace("(", "").replace('"', "").split(",")[0].strip() or code
                except Exception:  # noqa: BLE001
                    pass
    return "it" if code.lower().startswith(("it", "italian")) else "en"


def set_lang(code: str) -> str:
    global LANG
    LANG = code if code in LANGS else detect()
    return LANG


def t(text: str, **kw) -> str:
    """Traduce un testo dell'interfaccia (e inserisce i valori {nome})."""
    if LANG == "en":
        text = EN.get(text, text)
    return text.format(**kw) if kw else text


EN = {
    # --- profili, schede, valori dei menu
    "Musica": "Music", "Lavoro": "Work", "Relax": "Relax", "Cinema": "Cinema", "Gaming": "Gaming",
    "Luci": "Lights", "Schermo": "Screen", "Lavoro e Relax": "Work & Relax", "Profili": "Profiles",
    "intero": "full", "sinistra": "left", "destra": "right", "alto": "top", "basso": "bottom", "centro": "center",
    "verticale": "vertical", "orizzontale": "horizontal",
    "spenta": "off", "canale freddo": "cold channel", "canale caldo": "warm channel",
    "due zone (ratio)": "two zones (ratio)",
    "bianche": "white", "spente": "off",
    "Ultimo colore": "Last color", "Bianco tenue": "Soft white", "Spenta": "Off",
    "Leggera": "Light", "Bilanciata": "Balanced", "Massima": "Maximum",
    "Arcobaleno": "Rainbow", "Rave": "Rave", "Concerto": "Concert", "Party": "Party", "Christmas": "Christmas",
    "Lampadina": "Bulb", "Plafoniera": "Ceiling light", "Lampada da terra": "Floor lamp",
    "Lampada da tavolo": "Desk lamp", "Barra luminosa": "Light bar", "Striscia LED": "LED strip",
    "Ventola": "Fan", "RAM": "RAM", "Mouse": "Mouse", "Tastiera": "Keyboard", "Scheda video": "Graphics card",
    "CPU / scheda madre": "CPU / motherboard",
    "PC · ASUS Aura (scheda madre, GPU, ARGB)": "PC · ASUS Aura (motherboard, GPU, ARGB)",
    "PC · Corsair iCUE (RAM, ventole…)": "PC · Corsair iCUE (RAM, fans…)",
    "PC · OpenRGB (tutte le periferiche)": "PC · OpenRGB (all devices)",
    "Film e serie: transizioni morbide, luce più bassa, neri profondi.":
        "Movies and series: smooth transitions, lower light, deep blacks.",
    "Giochi: reazione rapida, colori vivi, luce piena.": "Games: fast reaction, vivid colors, full light.",
    "Le luci seguono l'audio del PC: pulsano sui bassi e cambiano colore.":
        "Lights follow your PC audio: they pulse on the bass and change color.",
    "Produttività: luce bianca neutra e uniforme, niente effetti.":
        "Productivity: neutral, even white light, no effects.",
    "Luce calda e bassa per rilassarsi.": "Warm, low light to unwind.",

    # --- scheda luce
    "questo PC": "this PC", "Intensità": "Intensity", "Morbidezza": "Smoothing", "Zona schermo": "Screen zone",
    "Avanzate  ▾": "Advanced  ▾", "Avanzate  ▴": "Advanced  ▴",
    "Intensità minima": "Minimum intensity", "Luce che resta nelle scene scure.": "Light kept in dark scenes.",
    "Con schermo nero": "On black screen",
    "Cosa fa la luce quando la sua zona è nera: tiene l'ultimo colore all'intensità minima, "
    "va su un bianco tenue o si spegne.":
        "What the light does when its zone is black: keeps the last color at minimum intensity, "
        "switches to a soft white or turns off.",
    "Saturazione luce": "Light saturation",
    "Colori più vivi (>1) o più tenui (<1) solo per questa luce.":
        "More vivid (>1) or softer (<1) colors for this light only.",
    "Aggiornamenti/sec": "Updates/sec",
    "Già impostato bene dai profili: di solito non serve toccarlo.":
        "Already set well by the profiles: usually no need to touch it.",
    "Luminosità segue schermo/musica": "Brightness follows screen/music",
    "Luce centrale": "Center light", "Prova": "Try", "Intensità centrale": "Center intensity",
    "Bianco per colori chiari (colori più tenui)": "White for light colors (softer colors)",
    "Colori diversi lungo la luce": "Different colors along the light",
    "Zone · direzione": "Zones · direction", "Inverti": "Reverse",
    "Divide lo schermo in N parti: verticale = dall'alto in basso, orizzontale = da sinistra a "
    "destra. «Inverti» ribalta l'ordine se il colore scorre al contrario.":
        "Splits the screen into N parts: vertical = top to bottom, horizontal = left to right. "
        "«Reverse» flips the order if the colors run the wrong way.",
    "Rimuovi luce": "Remove light",
    "Test «{name}»: rosso → verde → blu → bianco…": "Test «{name}»: red → green → blue → white…",
    "Test «{name}» inviato.": "Test «{name}» sent.",
    "Test «{name}» non riuscito: {e}": "Test «{name}» failed: {e}",
    "ICONA": "ICON",

    # --- aggiungi / collega
    "Aggiungi luce": "Add light", "AGGIUNGI LUCE": "ADD LIGHT",
    "Scegli il tipo. Le luci in rete (WiZ, Govee, WLED, LIFX, Yeelight) vogliono l'IP; hub e "
    "periferiche del PC si collegano con una procedura guidata.":
        "Choose the type. Network lights (WiZ, Govee, WLED, LIFX, Yeelight) need the IP; hubs and "
        "PC devices are connected with a guided setup.",
    "IP es. 192.168.1.50": "IP e.g. 192.168.1.50", "AGGIUNGI": "ADD",
    "si collega nel passo successivo": "connected in the next step",
    "Scrivi l'IP della luce (lo trovi nell'app del produttore).":
        "Enter the light's IP (you can find it in the manufacturer's app).",
    "Inserisci l'IP del Bridge Hue (app Hue → Impostazioni → Bridge Hue → ⓘ).\n"
    "Premi «Collega», poi entro 30 secondi premi il pulsante rotondo al centro del Bridge.":
        "Enter the Hue Bridge IP (Hue app → Settings → Hue Bridges → ⓘ).\n"
        "Press «Connect», then within 30 seconds press the round button on the Bridge.",
    "Inserisci l'IP dell'hub IKEA DIRIGERA.\n"
    "Premi «Collega», poi entro 60 secondi premi il pulsante d'azione sotto all'hub.":
        "Enter the IKEA DIRIGERA hub IP.\n"
        "Press «Connect», then within 60 seconds press the action button under the hub.",
    "Inserisci l'IP del Nanoleaf. Tieni premuto il tasto di accensione 5–7 secondi (i LED "
    "lampeggiano), poi premi subito «Collega».":
        "Enter the Nanoleaf IP. Hold the power button for 5–7 seconds (the LEDs flash), "
        "then press «Connect» right away.",
    "Indirizzo di Home Assistant (es. http://homeassistant.local:8123) e un token "
    "(profilo → Sicurezza → Token di accesso a lungo termine). Così usi qualsiasi luce di Home Assistant.":
        "Home Assistant address (e.g. http://homeassistant.local:8123) and a token "
        "(profile → Security → Long-lived access tokens). This lets you use any Home Assistant light.",
    "Scheda madre, scheda video e ARGB tramite il kit ASUS Aura di Armoury Crate. "
    "Se Armoury Crate non condivide le luci, usa «PC · OpenRGB».":
        "Motherboard, graphics card and ARGB through the ASUS Aura SDK of Armoury Crate. "
        "If Armoury Crate does not share the lights, use «PC · OpenRGB».",
    "Periferiche Razer tramite Razer Chroma: serve Synapse aperto con «Chroma Apps» attivo.":
        "Razer devices through Razer Chroma: Synapse must be open with «Chroma Apps» enabled.",
    "Periferiche Logitech G: serve G HUB aperto.": "Logitech G devices: G HUB must be open.",
    "RAM e periferiche Corsair: serve iCUE aperto con «Abilita SDK» attivo. Usa una sola strada "
    "per la RAM (iCUE oppure Armoury Crate).":
        "Corsair RAM and devices: iCUE must be open with «Enable SDK» on. Use only one program "
        "for the RAM (iCUE or Armoury Crate).",
    "OpenRGB aperto (una sola volta) con il server SDK avviato. Scegli il dispositivo intero oppure "
    "le singole zone (es. le prese ARGB della scheda madre): non entrambi.":
        "OpenRGB open (only one instance) with the SDK server started. Choose the whole device or "
        "its single zones (e.g. the motherboard ARGB headers): not both.",
    "Collega {kind}": "Connect {kind}", "Indirizzo": "Address", "COLLEGA": "CONNECT",
    "AGGIUNGI SELEZIONATE": "ADD SELECTED",
    "inserisci l'indirizzo": "enter the address",
    "Premi ora il pulsante sul Bridge Hue…": "Press the button on the Hue Bridge now…",
    "In attesa del Nanoleaf…": "Waiting for the Nanoleaf…",
    "Premi ora il pulsante d'azione sotto l'hub DIRIGERA…": "Press the action button under the DIRIGERA hub now…",
    "abbinamento non riuscito (pulsante non premuto in tempo?)": "pairing failed (button not pressed in time?)",
    "Errore: {e}": "Error: {e}", "  (solo bianco)": "  (white only)",
    "Collegato. Trovate {n} luci: scegli quali usare.": "Connected. Found {n} lights: choose which ones to use.",
    "Collegato, ma non ho trovato luci.": "Connected, but no lights were found.",
    "Aggiunte {n} luci.": "Added {n} lights.",

    # --- diagnostica
    "Diagnostica periferiche PC": "PC device diagnostics", "> controllo in corso…\n": "> checking…\n",
    "Diagnostica copiata negli appunti.": "Diagnostics copied to the clipboard.", "COPIA TESTO": "COPY TEXT",
    "Errore diagnostica: {e}": "Diagnostics error: {e}",

    # --- finestra principale
    "▶  AVVIA": "▶  START", "■  FERMA": "■  STOP", "> pronto": "> ready", "Diagnostica PC": "PC diagnostics",
    "  {app}  ·  un progetto di ": "  {app}  ·  a project by ", "Lingua": "Language",
    "Intensità generale": "Master intensity",
    "Alza o abbassa tutte le luci insieme (vale anche per Musica, Lavoro e Relax).":
        "Raises or lowers all lights together (also applies to Music, Work and Relax).",
    "Saturazione": "Saturation",
    "1.0 = colori come sullo schermo. Più alto = più vivi.": "1.0 = colors as on screen. Higher = more vivid.",
    "Correzione colore LED": "LED color correction",
    "Luci troppo chiare/slavate → alza; troppo cupe → abbassa.": "Lights too pale/washed out → raise; too dark → lower.",
    "Soglia nero": "Black threshold",
    "Sotto questa luminosità lo schermo è considerato nero.": "Below this brightness the screen counts as black.",
    "FPS cattura": "Capture FPS", "Quante volte al secondo viene letto lo schermo.": "How many times per second the screen is read.",
    "Prestazioni": "Performance",
    "Leggera: per PC poco potenti o portatili (max 15 aggiornamenti/s). Bilanciata: consigliata. "
    "Massima: reazione più rapida, usa più CPU. In tutti i casi, quando lo schermo è fermo l'app "
    "rallenta da sola.":
        "Light: for low-end PCs and laptops (max 15 updates/s). Balanced: recommended. "
        "Maximum: fastest reaction, uses more CPU. In every mode the app slows down by itself "
        "when the screen is still.",
    "💼 Lavoro e 🌙 Relax fermano gli effetti e accendono una luce fissa. "
    "2700 K = calda · 4000 K = neutra · 6500 K = fredda.":
        "💼 Work and 🌙 Relax stop the effects and turn on a steady light. "
        "2700 K = warm · 4000 K = neutral · 6500 K = cool.",
    "Lavoro · tonalità (K)": "Work · color temp (K)", "Lavoro · intensità": "Work · intensity",
    "Relax · tonalità (K)": "Relax · color temp (K)", "Relax · intensità": "Relax · intensity",
    "Barre Govee": "Govee bars",
    "Regola le luci come ti piace, poi salvale come profilo personale. "
    "I profili pronti (Cinema, Gaming…) restano sempre disponibili in alto.":
        "Set the lights the way you like, then save them as a personal profile. "
        "The built-in profiles (Cinema, Gaming…) are always available at the top.",
    "SALVA ATTUALE": "SAVE CURRENT", "Elimina": "Delete",
    "Le luci seguono l'audio che esce dal PC (Spotify, YouTube, giochi): pulsano sui bassi e cambiano "
    "colore a ritmo. Non serve il microfono.":
        "Lights follow the audio coming out of your PC (Spotify, YouTube, games): they pulse on the bass "
        "and change color to the beat. No microphone needed.",
    "COLORI": "COLORS", "Sensibilità": "Sensitivity",
    "Più alta = reagisce anche a volume basso e a più colpi.": "Higher = reacts even at low volume and to more beats.",
    "Velocità colori": "Color speed", "Lampo sui bassi": "Flash on bass",
    "Nessuna luce.\nPremi 🔍 per cercarle o + per aggiungerne una.":
        "No lights yet.\nPress 🔍 to search for them or + to add one.",
    "Profilo personale «{name}».": "Personal profile «{name}».",
    "{name}: luce fissa {k} K al {b}%.": "{name}: steady light {k} K at {b}%.",
    "luce fissa {k} K al {b}%.": "steady light {k} K at {b}%.",
    "Nome del profilo:": "Profile name:", "Salva profilo": "Save profile",
    "Questo nome è già usato da un profilo pronto: scegline un altro.":
        "This name is already used by a built-in profile: choose another one.",
    "Profilo «{name}» salvato.": "Profile «{name}» saved.",
    "Scegli prima un tuo profilo dal menu.": "First choose one of your profiles from the menu.",
    "Profilo «{name}» eliminato.": "Profile «{name}» deleted.",
    "Ricerca luci in corso (circa 10 secondi)…": "Searching for lights (about 10 seconds)…",
    "Errore ricerca: {e}": "Search error: {e}", "nessuna rete": "no network",
    "Trovate {n} luci ({added} nuove) · reti: {nets}": "Found {n} lights ({added} new) · networks: {nets}",
    " · da collegare con «AGGIUNGI»: ": " · connect with «ADD»: ",
    " · nessuna risposta: controlla firewall (rete Privata) e le opzioni LAN nelle app.":
        " · no answer: check the firewall (Private network) and the LAN options in the apps.",
    "fermo": "stopped", "musica": "music", "schermo": "screen",
    "{profile} · sync {what} · {fps} agg/s": "{profile} · sync {what} · {fps} upd/s",
    " · risparmio (schermo fermo)": " · power saving (still screen)",
    " · ⚠ non raggiungibili: {who}": " · ⚠ unreachable: {who}",
    "La lingua cambia al riavvio: riapro OpenAmbient…": "Language changes on restart: reopening OpenAmbient…",

    # --- motore (core)
    "Fermo": "Stopped", "Errore": "Error",
    "Errore: manca il pacchetto 'mss' (pip install mss)": "Error: the 'mss' package is missing (pip install mss)",
    "Errore: audio non disponibile ({e})": "Error: audio not available ({e})",
    "Porta 4002 occupata: chiudi Govee Desktop (anche dalla barra delle icone) e riprova.":
        "Port 4002 is busy: close Govee Desktop (also from the system tray) and try again.",
    "Modello plafoniera: {model} · guarda quando si accende la luce centrale…":
        "Ceiling light model: {model} · watch when the center light turns on…",
    "Prova 1/4 · solo anello (rosso)": "Test 1/4 · ring only (red)",
    "Prova 2/4 · canale freddo": "Test 2/4 · cold channel",
    "Prova 3/4 · canale caldo": "Test 3/4 · warm channel",
    "Prova 4/4 · due zone (ratio)": "Test 4/4 · two zones (ratio)",
    "Fatto: scegli in «Luce centrale» il metodo con cui si è accesa (2, 3 o 4).":
        "Done: in «Center light» choose the method that turned it on (2, 3 or 4).",

    # --- marche (brands)
    " · non è in modalità Direct: in OpenRGB selezionalo e scegli Mode → Direct":
        " · not in Direct mode: select it in OpenRGB and choose Mode → Direct",
    " · ATTENZIONE: 0 LED configurati. In OpenRGB scegli la zona (es. «Aura Addressable 1»), "
    "premi Edit Device / Resize e inserisci il numero di LED, poi riavvia OpenAmbient":
        " · WARNING: 0 LEDs configured. In OpenRGB pick the zone (e.g. «Aura Addressable 1»), "
        "press Edit Device / Resize and enter the number of LEDs, then restart OpenAmbient",
    "connessione inattesa": "unexpected connection", "Hub IKEA DIRIGERA": "IKEA DIRIGERA hub",
    "OpenRGB: dispositivo «{name}» non trovato": "OpenRGB: device «{name}» not found",

    # --- periferiche PC (pcsdk)
    "Mouse Razer": "Razer mouse", "Tastiera Razer": "Razer keyboard", "Tappetino Razer": "Razer mousepad",
    "Cuffie Razer": "Razer headset", "Chroma Link (altri dispositivi)": "Chroma Link (other devices)",
    "Keypad Razer": "Razer keypad", "Tappetino": "Mousepad", "Cuffie": "Headset", "Ventole": "Fans",
    "Controller LED": "LED controller", "Dissipatore": "Cooler", "Scheda madre": "Motherboard",
    "Dispositivo": "Device", "ARGB (ventole Lian Li / strisce)": "ARGB (Lian Li fans / strips)",
    "Logitech G (mouse e tastiera)": "Logitech G (mouse and keyboard)",
    "ASUS Aura non disponibile ({e})": "ASUS Aura not available ({e})",
    "Razer Chroma non disponibile ({e}). Serve Razer Synapse aperto.":
        "Razer Chroma not available ({e}). Razer Synapse must be open.",
    "Logitech non disponibile ({e}). Serve Logitech G HUB installato e aperto.":
        "Logitech not available ({e}). Logitech G HUB must be installed and open.",
    "Corsair non disponibile ({e})": "Corsair not available ({e})",
    "Armoury Crate non espone dispositivi al kit Aura · ": "Armoury Crate does not expose devices to the Aura SDK · ",
    "SDK LED di G HUB non trovato": "G HUB LED SDK not found",
    "G HUB non risponde (è aperto?)": "G HUB is not responding (is it open?)",
    "iCUE non risponde: deve essere aperto, con Impostazioni → «Abilita SDK» attivo":
        "iCUE is not responding: it must be open, with Settings → «Enable SDK» on",
    "Amministratore: n/d": "Administrator: n/a", "sì": "yes", "no": "no",
    "  componente aura.sdk.1: registrato": "  aura.sdk.1 component: registered",
    "  componente aura.sdk.1: NON registrato → Armoury Crate: installa «Aura Sync» e riavvia":
        "  aura.sdk.1 component: NOT registered → Armoury Crate: install «Aura Sync» and restart",
    "  pywin32: MANCA ({e}) → riavvia avvia.bat": "  pywin32: MISSING ({e}) → run avvia.bat again",
    "  Chroma SDK: in ascolto": "  Chroma SDK: listening",
    "  Chroma SDK: non risponde (Synapse chiuso o non installato)":
        "  Chroma SDK: not responding (Synapse closed or not installed)",
    "  SDK LED: {p}": "  LED SDK: {p}", "non trovato (G HUB non installato?)": "not found (G HUB not installed?)",
    "  pacchetto cuesdk: ok": "  cuesdk package: ok",
    "  server SDK: attivo": "  SDK server: running", "  server SDK: non attivo (facoltativo)":
        "  SDK server: not running (optional)",
    "  {dev}: modalità «{mode}» · Direct {state}": "  {dev}: mode «{mode}» · Direct {state}",
    "disponibile": "available", "NON disponibile": "NOT available",
    "  errore lettura dispositivi: {e}": "  error reading devices: {e}",
    "  dispositivo illeggibile: {e}": "  unreadable device: {e}",
}
EN.update({
    "componente Aura SDK non registrato: in Armoury Crate installa/aggiorna «Aura Sync» e riavvia il PC ({e})":
        "Aura SDK component not registered: in Armoury Crate install/update «Aura Sync» and restart the PC ({e})",
    "Amministratore: {v}": "Administrator: {v}",
    "  trovato: {name} ({n} LED)": "  found: {name} ({n} LEDs)",
    "  errore: {e}": "  error: {e}",
    "sconosciuto": "unknown",
    "modalità OpenRGB «{m}» · {n} LED{extra}{hint}": "OpenRGB mode «{m}» · {n} LEDs{extra}{hint}",
    " · errore: {e}": " · error: {e}",
    "{name} (tutto, {n} LED)": "{name} (all, {n} LEDs)",
})
EN.update({
    "bordo sinistro": "left edge", "bordo destro": "right edge", "bordo alto": "top edge", "bordo basso": "bottom edge",
    "BILANCIAMENTO COLORE": "COLOR BALANCE", "Rosso": "Red", "Verde": "Green", "Blu": "Blue",
    "Arancione": "Orange", "Giallo": "Yellow", "Ciano": "Cyan", "Viola": "Purple", "Magenta": "Magenta",
    "Bianco": "White",
    "Ogni marca di LED ha la sua tinta. Apri «Test colori» (scheda Schermo): se il bianco della "
    "luce tira al blu abbassa il Blu, se tira al verde abbassa il Verde, finché assomiglia allo "
    "schermo.":
        "Every LED brand has its own tint. Open «Color test» (Screen tab): if the light's white looks bluish "
        "lower Blue, if it looks greenish lower Green, until it matches the screen.",
    "Metodo colore": "Color method", "Dominante (preciso)": "Dominant (accurate)", "Media": "Average",
    "TEST COLORI": "COLOR TEST",
    "Dominante: ogni luce prende il colore che prevale nella sua zona (un cielo blu con un dettaglio "
    "arancione resta blu). Media: mescola tutti i colori della zona, più morbido ma può creare tinte "
    "che sullo schermo non ci sono. «Test colori» mostra colori puri a tutto schermo per confrontare "
    "luci e monitor.":
        "Dominant: each light takes the color that prevails in its zone (a blue sky with an orange detail "
        "stays blue). Average: blends all colors in the zone, smoother but it can create tints that aren't "
        "on screen. «Color test» shows pure colors full screen to compare lights and monitor.",
    "Clic o Esc per chiudere · spazio = colore successivo": "Click or Esc to close · space = next color",
})

EN.update({
    "Avvia con il computer": "Start with the computer",
    "All'accensione OpenAmbient parte ridotto a icona e riprende l'ultimo profilo usato. Se OpenRGB, "
    "iCUE o Synapse partono dopo, le loro luci vengono ricollegate da sole entro pochi secondi.":
        "At startup OpenAmbient opens minimized and resumes the last profile you used. If OpenRGB, iCUE or "
        "Synapse start later, their lights reconnect by themselves within a few seconds.",
    "Avvio automatico attivo.": "Start with the computer: on.",
    "Avvio automatico disattivato.": "Start with the computer: off.",
})
EN.update({
    "PC · be quiet! (cooler e ventole ARGB)": "PC · be quiet! (ARGB coolers and fans)",
    "be quiet! non ha un suo programma per le luci: cooler (Dark Rock, Pure Loop, Silent Loop…) e "
    "ventole Light Wings si collegano a una presa ARGB a 3 pin della scheda madre o a un hub ARGB, e si "
    "comandano tramite OpenRGB. Apri OpenRGB con il server SDK avviato, premi «Collega» e scegli la "
    "presa a cui è collegato il cooler (es. «Aura Addressable 3»). Se la presa risulta con 0 LED, in "
    "OpenRGB selezionala → Resize e inserisci il numero di LED.":
        "be quiet! has no lighting software of its own: coolers (Dark Rock, Pure Loop, Silent Loop…) and Light "
        "Wings fans plug into a 3-pin ARGB header on the motherboard or an ARGB hub, and are controlled through "
        "OpenRGB. Open OpenRGB with the SDK server started, press «Connect» and pick the header the cooler is "
        "plugged into (e.g. «Aura Addressable 3»). If the header shows 0 LEDs, select it in OpenRGB → Resize "
        "and enter the number of LEDs.",
    "APRI OPENRGB": "OPEN OPENRGB", "TROVA OPENRGB…": "FIND OPENRGB…", "Dove si trova OpenRGB?": "Where is OpenRGB?",
    "Apri anche OpenRGB": "Also open OpenRGB",
    "OpenRGB non è aperto (o il suo server è spento): {names} restano spente. Aprilo e "
    "attiva «SDK Server → Start Server»: le luci si collegano da sole.":
        "OpenRGB isn't open (or its server is off): {names} stay off. Open it and turn on "
        "«SDK Server → Start Server»: the lights connect by themselves.",
    "{sw} non risponde: {names}. Aprilo, le luci si collegano da sole.":
        "{sw} isn't responding: {names}. Open it and the lights connect by themselves.",
    "Non raggiungibili in rete: {names}. Controlla che siano accese e sulla stessa rete.":
        "Unreachable on the network: {names}. Check that they're powered on and on the same network.",
    "Apro OpenRGB… le luci si collegano appena è pronto.": "Opening OpenRGB… the lights connect as soon as it's ready.",
    "iCUE (con «Abilita SDK»)": "iCUE (with «Enable SDK»)",
})
EN.update({
    "OPENAMBIENT È GIÀ APERTO": "OPENAMBIENT IS ALREADY OPEN",
    "C'è già una copia di OpenAmbient in esecuzione (magari ridotta a icona o vicino all'orologio).":
        "A copy of OpenAmbient is already running (maybe minimized or near the clock).",
    "Ci sono {n} copie di OpenAmbient nei processi, anche di versioni precedenti: possono "
    "comandare le luci insieme e farle sfarfallare.":
        "There are {n} copies of OpenAmbient among the running processes, including older versions: they can "
        "drive the lights at the same time and make them flicker.",
    "MOSTRA QUELLA APERTA": "SHOW THE OPEN ONE", "CHIUDI LE ALTRE E APRI": "CLOSE OTHERS AND OPEN",
    "Annulla": "Cancel",
})
EN.update({
    "Govee (Bluetooth)": "Govee (Bluetooth)",
    "LUCE FISSA · niente sync": "STATIC LIGHT · no sync", "SYNC MUSICA ›": "SYNC MUSIC ›",
    "SYNC SCHERMO ›": "SYNC SCREEN ›",
    "«{name}» è un profilo a luce fissa: START accende solo la luce, senza sync. "
    "Per le luci che seguono lo schermo scegli Gaming o Cinema, per la musica scegli Musica.":
        "«{name}» is a static-light profile: START only turns the light on, with no sync. For lights that "
        "follow the screen pick Gaming or Cinema, for music pick Music.",
    "Non riesco a chiudere l'altra copia di OpenAmbient: probabilmente è stata aperta come "
    "amministratore. Chiudila dall'icona vicino all'orologio (tasto destro → Esci) oppure da "
    "Gestione attività, poi riapri OpenAmbient.":
        "I can't close the other copy of OpenAmbient: it was probably started as administrator. Close it from "
        "the icon next to the clock (right-click → Quit) or from Task Manager, then open OpenAmbient again.",
    "Comando colore": "Colour command", "Automatico": "Automatic",
    "Ogni famiglia di luci Govee capisce un comando colore diverso. Se la luce si accende ma "
    "non cambia colore, prova A, B e C premendo «Prova» ogni volta: tieni quello con cui "
    "lampeggia rosso → verde → blu.":
        "Each family of Govee lights understands a different colour command. If the light turns on but doesn't "
        "change colour, try A, B and C, pressing «Try» each time: keep the one that flashes red → green → blue.",
    "Cerco luci Govee Bluetooth vicine (circa 6 secondi)…": "Looking for nearby Govee Bluetooth lights (about 6 seconds)…",
    "Lampadine e strisce Govee via Bluetooth: per i modelli che nell'app Govee Home non hanno "
    "«LAN Control». Serve il Bluetooth del computer acceso e la luce entro pochi metri. Prima di premere "
    "«Collega» chiudi l'app Govee sul telefono: la luce accetta una sola connessione Bluetooth alla volta "
    "(dal telefono resta comandabile via Wi-Fi). Se hai «LAN Control», usa invece «Govee»: è più veloce.":
        "Govee bulbs and strips over Bluetooth: for models without «LAN Control» in the Govee Home app. The "
        "computer's Bluetooth must be on and the light within a few metres. Before pressing «Connect», close the "
        "Govee app on your phone: the light accepts only one Bluetooth connection at a time (your phone can still "
        "control it over Wi-Fi). If you have «LAN Control», use «Govee» instead: it's faster.",
    "luce Govee non trovata via Bluetooth: è accesa e vicina al PC? chiudi l'app Govee sul telefono":
        "Govee light not found over Bluetooth: is it on and near the PC? close the Govee app on your phone",
    "questo dispositivo Govee non espone il canale di comando Bluetooth":
        "this Govee device doesn't expose the Bluetooth command channel",
    "questo modello Govee usa il Bluetooth cifrato, non ancora supportato da OpenAmbient":
        "this Govee model uses encrypted Bluetooth, not yet supported by OpenAmbient",
    "Lotus Lantern / ELK-BLEDOM (Bluetooth)": "Lotus Lantern / ELK-BLEDOM (Bluetooth)",
    "Cerco strisce Bluetooth vicine (circa 6 secondi)…": "Looking for nearby Bluetooth strips (about 6 seconds)…",
    "Strisce LED Bluetooth comandate dalle app Lotus Lantern, LotusLamp X o duoCo Strip (nome Bluetooth "
    "ELK-BLEDOM, MELK, LEDBLE…). Serve il Bluetooth del computer acceso e la striscia vicina. Prima di "
    "premere «Collega» chiudi del tutto l'app sul telefono: la striscia accetta una sola connessione alla "
    "volta.":
        "Bluetooth LED strips controlled by the Lotus Lantern, LotusLamp X or duoCo Strip apps (Bluetooth name "
        "ELK-BLEDOM, MELK, LEDBLE…). The computer's Bluetooth must be on and the strip nearby. Before pressing "
        "«Connect», fully close the app on your phone: the strip accepts only one connection at a time.",
})
EN.update({"la striscia Bluetooth non risponde": "the Bluetooth strip isn't responding"})
EN.update({
    "striscia Bluetooth non trovata: è accesa e vicina? chiudi l'app sul telefono":
        "Bluetooth strip not found: is it on and nearby? close the app on your phone",
    "questo modello usa comandi cifrati, non ancora supportato": "this model uses encrypted commands, not supported yet",
    "modello di striscia non supportato (nessun canale di comando)": "unsupported strip model (no command channel)",
})
EN.update({"> prova Bluetooth in corso (circa 30 secondi)…": "> Bluetooth test in progress (about 30 seconds)…"})

EN.update({
    "collegamento Bluetooth non riuscito: segnale debole? avvicina la striscia al PC":
        "Bluetooth connection failed: weak signal? move the strip closer to the PC",
})

EN.update({
    "OpenAmbient sta spegnendo le luci…": "OpenAmbient is turning off the lights…",
    "luci spente (PC in pausa).": "lights off (PC paused).",
    "luci riaccese.": "lights back on.",
    "Spegni le luci quando chiudi l'app o spegni il Mac": "Turn off the lights when you quit the app or shut down the Mac",
    "Spegni le luci quando spegni il PC": "Turn off the lights when you shut down the PC",
    "…in standby": "…on sleep",
    "…quando blocchi il PC (Win+L)": "…when you lock the PC (Win+L)",
    "…quando lo schermo si spegne": "…when the screen turns off",
    "Le luci si abbassano dolcemente fino a spegnersi. Dopo standby, blocco o schermo spento si riaccendono da sole con l'ultimo profilo.":
        "The lights dim smoothly until they turn off. After sleep, lock or screen off they come back on by themselves with the last profile.",
    "Le luci si abbassano dolcemente fino a spegnersi.": "The lights dim smoothly until they turn off.",
})

EN.update({
    "{name} accesa.": "{name} on.",
    "{name} spenta.": "{name} off.",
})

EN.update({
    "Esporta": "Export",
    "Importa": "Import",
    "Esporta configurazione": "Export configuration",
    "Importa configurazione": "Import configuration",
    "Backup OpenAmbient": "OpenAmbient backup",
    "Esportate {n} luci e le impostazioni in {f}. Contiene le chiavi di abbinamento: tienilo per te.":
        "Exported {n} lights and the settings to {f}. It contains the pairing keys: keep it private.",
    "Impossibile importare: {e}": "Can't import: {e}",
    "Il backup contiene {n} luci. Sostituisce le luci, i profili e le impostazioni attuali.\n\nSu un PC nuovo controlla poi che gli indirizzi IP delle luci siano gli stessi (🔍 per ricercarle) e che OpenRGB abbia le stesse zone.\n\nContinuare?":
        "The backup contains {n} lights. It replaces the current lights, profiles and settings.\n\nOn a new PC, then check that the lights' IP addresses are the same (🔍 to search them again) and that OpenRGB has the same zones.\n\nContinue?",
    "file troppo grande: non è un backup di OpenAmbient": "file too large: not an OpenAmbient backup",
    "file non leggibile ({e})": "unreadable file ({e})",
    "questo file non è un backup di OpenAmbient": "this file is not an OpenAmbient backup",
    "backup creato da una versione più nuova: aggiorna OpenAmbient": "backup made by a newer version: update OpenAmbient",
    "SCARICA": "DOWNLOAD", "Ignora": "Ignore",
    "Avvisami quando c'è una nuova versione": "Tell me when a new version is available",
    "È disponibile OpenAmbient v{new} (hai la v{cur}). Scarica lo zip, chiudi OpenAmbient e sostituisci la "
    "cartella: le impostazioni restano.":
        "OpenAmbient v{new} is available (you have v{cur}). Download the zip, close OpenAmbient and replace the "
        "folder: your settings are kept.",
    "elenco luci non valido nel file": "invalid light list in the file",
    "impostazioni non valide nel file ({e})": "invalid settings in the file ({e})",
})

EN.update({
    "STANZA": "ROOM",
    "Tutte le luci accese.": "All lights on.",
    "Tutte le luci del gruppo spente.": "All lights in the group off.",
    "Mappa": "Map",
    "SCHERMO": "SCREEN",
    "TUTTO LO SCHERMO": "WHOLE SCREEN",
    "Trascina ogni luce dove si trova rispetto al monitor: prende il colore da quella parte dello schermo. Vicino al bordo usa solo la fascia esterna; nel riquadro in alto a sinistra segue tutto lo schermo. Clic su una luce per aprirne le impostazioni.":
        "Drag each light to where it is relative to the monitor: it takes the color from that part of the screen. Close to the edge it uses only the outer strip; in the top-left box it follows the whole screen. Click a light to open its settings.",
    "{name}: ora segue la zona «{zone}».": "{name}: now follows the «{zone}» zone.",
    "{profile} · sync {what}": "{profile} · sync {what}",
    "Apri OpenAmbient": "Open OpenAmbient",
    "■  Ferma": "■  Stop",
    "▶  Avvia": "▶  Start",
    "Profilo": "Profile",
    "Esci": "Quit",
    "OpenAmbient continua a funzionare qui. Clic destro sull'icona per fermarlo o uscire.":
        "OpenAmbient keeps running here. Right-click the icon to stop it or quit.",
    "Chiudendo la finestra resta attivo vicino all'orologio": "Keep running next to the clock when the window is closed",
})
