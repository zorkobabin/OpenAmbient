<p align="center"><img src="docs/icon.png" width="110"></p>

<h1 align="center">OpenAmbient</h1>
<p align="center"><a href="README.md">English</a> · <b>Italiano</b></p>
<p align="center"><b>Le luci della stanza seguono lo schermo e la musica del PC.</b><br>
Un progetto di <b>Zoran Pavlovic</b> · open source (GPL-3.0) · Windows e macOS</p>

---

OpenAmbient cattura i colori dello schermo (o l'audio del PC) e li invia **in rete locale** alle luci smart
della stanza e all'RGB del PC: niente cloud, niente account.

<p align="center">
  <a href="https://github.com/zorkobabin/OpenAmbient/releases/latest"><b>⬇️ Scarica OpenAmbient per Windows / macOS</b></a>
</p>

<p align="center">
  <img src="docs/screenshots/luci.png" width="31%" alt="Le luci">
  <img src="docs/screenshots/dettaglio.png" width="31%" alt="Impostazioni di una luce">
  <img src="docs/screenshots/musica.png" width="31%" alt="Profilo Musica">
</p>

## Profili con un clic
| | |
|---|---|
| 🎬 **Cinema** | segue lo schermo, transizioni morbide, luce più bassa |
| 🎮 **Gaming** | segue lo schermo, reazione rapida, colori vivi |
| 🎵 **Musica** | segue l'audio del PC: pulsa sui bassi e cambia colore |
| 💼 **Lavoro** | luce bianca neutra fissa |
| 🌙 **Relax** | luce calda e bassa fissa |

Nel profilo Musica puoi scegliere la combinazione di colori: **Arcobaleno, Rave, Concerto, Party, Christmas**.

L'app è in **italiano e inglese**: si sceglie in basso a destra (IT / EN).

Ogni luce ha la sua icona (lampadina, plafoniera, lampada da terra/tavolo, barra, striscia LED, ventola, RAM,
mouse, tastiera, scheda video, CPU): cliccando la scheda si apre il menu completo con la scelta dell'icona.

## Precisione dei colori
- **Metodo colore** (scheda Schermo): *Dominante* (predefinito) prende il colore che prevale nella zona di ogni
  luce, così una scena blu con un dettaglio arancione resta blu invece di diventare una tinta che sullo schermo non
  c'è; *Media* mescola tutto, più morbido. Scene bianche e grigie restano bianche invece di diventare colorate.
- **Zone bordo**: *bordo sinistro/destro/alto/basso* usano solo il 12% esterno dello schermo, come l'Ambilight
  delle TV: ideali per le luci accanto al monitor (es. il case del PC a destra).
- **Bilanciamento colore** per ogni luce (Avanzate): guadagno rosso/verde/blu per correggere la tinta dei LED.
- **Test colori** (scheda Schermo): colori puri a tutto schermo per confrontare luci e monitor.

## Prestazioni
In *Schermo → Prestazioni*: **Leggera** (PC poco potenti/portatili), **Bilanciata** (consigliata), **Massima**.
Quando l'immagine è ferma (desktop, pausa) l'app rallenta da sola per risparmiare CPU.

## Limiti noti
- Giochi in schermo intero *esclusivo*: possono risultare neri alla cattura → usa *finestra senza bordi*.
- Video protetti (Netflix, Prime, Disney+ nel browser): la cattura dà nero → le luci scendono al minimo.
- Con l'HDR di Windows attivo i colori catturati possono risultare più spenti.
- Le luci Wi-Fi accettano un numero limitato di comandi al secondo (WiZ ~10, Bridge Hue ~10 in totale):
  per l'effetto più reattivo usa luci "veloci" (Govee, WLED, LIFX, RGB del PC).

## Luci compatibili
**Bluetooth:** strisce LED Lotus Lantern / ELK-BLEDOM (app Lotus Lantern, LotusLamp X, duoCo Strip) e luci Govee senza *LAN Control* (voce «Govee (Bluetooth)»; i modelli Govee più recenti con Bluetooth cifrato non sono ancora supportati).
**In rete:** WiZ · Govee (LAN) · Philips Hue (Bridge) · IKEA DIRIGERA · Nanoleaf · WLED · LIFX · Yeelight ·
Home Assistant (per Tapo, Matter, Shelly, Zigbee…).
**Periferiche PC:** Razer Chroma (Synapse) · Logitech G (G HUB) · Corsair iCUE (RAM, ventole…) · ASUS Aura
(Armoury Crate) · OpenRGB (schede madri, schede video, ventole ARGB, Strimer…) · cooler e ventole ARGB be quiet!
(tramite la presa ARGB della scheda madre, con OpenRGB).

*I nomi dei prodotti sono marchi dei rispettivi proprietari e sono citati solo per indicare la compatibilità.
OpenAmbient non è affiliato né approvato da nessuno di essi.*

## Download
| Versione | Per chi | Come |
|---|---|---|
| **Portable** (consigliata) | tutti | scarica `OpenAmbient-portable.zip` da [Releases](https://github.com/zorkobabin/OpenAmbient/releases/latest), estrai, apri `OpenAmbient.exe` |
| **macOS** (Apple Silicon) | chi ha un Mac | scarica `OpenAmbient-macOS.zip` da [Releases](https://github.com/zorkobabin/OpenAmbient/releases/latest), estrai, sposta `OpenAmbient.app` in Applicazioni. L'app non è notarizzata: la prima volta *clic destro → Apri* (oppure *Impostazioni di Sistema → Privacy e sicurezza → Apri comunque*) |
| **Dal codice** | chi vuole modificarlo | installa [Python 3.11+](https://www.python.org/downloads/windows/) (spunta *Add python.exe to PATH*), scarica il codice (*Code → Download ZIP*), doppio clic su `avvia.bat` |

Su macOS dal codice usa `avvia.command` (Python da python.org). Sui Mac Intel usa la versione dal codice.

La versione portable non installa nulla. Le impostazioni stanno in `%APPDATA%\OpenAmbient` (su Mac in `~/Library/Application Support/OpenAmbient`): per aggiornare basta sostituire la cartella dell'app, le impostazioni restano. Quando esce una nuova versione OpenAmbient te lo segnala con un link a questa pagina (non scarica né installa nulla da solo; si disattiva nelle impostazioni).
Vuoi tutto su chiavetta? Crea un file vuoto `portable.txt` accanto a `OpenAmbient.exe`: le impostazioni resteranno nella cartella `data` lì accanto.
Puoi verificare che il file sia quello originale confrontando l'impronta SHA-256 con il file `.sha256` della release.
Windows può avvisare "editore sconosciuto" perché l'exe non è firmato: *Ulteriori informazioni → Esegui comunque*.

## Cosa serve
Per le **luci della stanza** non serve altro: bastano le luci collegate alla stessa rete del PC.
Per le **periferiche del PC** serve il programma del produttore (solo quelli dei dispositivi che hai):

| Dispositivi | Programma da installare | Cosa attivare |
|---|---|---|
| Razer (mouse, tastiere…) | [Razer Synapse 4 + Chroma](https://www.razer.com/synapse-4) | *Chroma Connect / app di terze parti* attivo |
| Logitech G | [Logitech G HUB](https://www.logitechg.com/innovation/g-hub.html) | *Consenti ai giochi e alle applicazioni di controllare l'illuminazione* |
| Corsair (RAM, ventole, periferiche) | [Corsair iCUE](https://www.corsair.com/s/downloads) | *Impostazioni → Abilita SDK* |
| ASUS Aura (scheda madre, GPU) | [Armoury Crate](https://www.asus.com/supportonly/Armoury%20Crate/HelpDesk_Download/) | se OpenAmbient non vede nulla, usa OpenRGB |
| Tutto il resto dell'RGB del PC (schede madri, schede video, ventole ARGB, Lian Li Strimer…) | [OpenRGB 1.0 o successivo](https://openrgb.org/releases.html) | *SDK Server → Start Server* (solo su questo PC) |

**Strisce Lotus Lantern:** serve il Bluetooth del computer; chiudi l'app sul telefono prima di collegarle (la
striscia accetta una connessione alla volta). Il Bluetooth è più lento del Wi-Fi: fino a ~15 cambi colore al secondo.

Nelle app delle luci di rete attiva il controllo locale: **WiZ** → *Impostazioni → Consenti comunicazione locale*;
**Govee Home** → luce → *LAN Control*; **Yeelight** → *Controllo LAN*. Hue, IKEA e Nanoleaf si abbinano dall'app
(procedura guidata col pulsante **+**).

## Guida rapida
1. **Apri OpenAmbient** e premi 🔍: cerca da solo le luci nella rete e le periferiche del PC.
   Quelle che non trova le aggiungi con **+**.
2. **Prova ogni luce** con *TEST* (lampeggia rosso, verde, blu) per riconoscerla.
3. **Scegli un profilo** in alto: Cinema, Gaming, Musica, Lavoro, Relax. Lo schermo/la musica partono da soli.
4. **Clic su una scheda** per le regolazioni: intensità, morbidezza, zona dello schermo, icona e, in *Avanzate*,
   intensità minima, comportamento con schermo nero, colori diversi per zona.
5. **Avvia/Ferma** col pulsante verde in alto a destra.

**Se la ricerca non trova le luci:** clic destro su `consenti_firewall.bat` (nella portable: stesso nome nella
cartella) → *Esegui come amministratore*. Apre il firewall **solo** per OpenAmbient e **solo** sulle reti *Private*;
controlla anche che la rete Wi-Fi di casa sia impostata come *Privata* in Windows.
**Se una periferica del PC non compare:** controlla che il programma del produttore sia aperto e che l'opzione
della tabella sopra sia attiva, poi premi *Diagnostica PC*.

## Devo aprire OpenRGB prima?
OpenRGB deve essere **aperto con il server SDK acceso** per le periferiche che comanda, ma l'ordine non conta:
finché è chiuso OpenAmbient mostra un avviso (con il pulsante **Apri OpenRGB**) e le luci si collegano da sole
appena è pronto. Attiva *Schermo → Apri anche OpenRGB* e lo apre OpenAmbient per te. Lo stesso vale per iCUE,
Synapse e G HUB.

## Una sola copia alla volta
Se apri OpenAmbient mentre è già in esecuzione (anche ridotto a icona, o una versione vecchia rimasta nei processi),
ti chiede se **mostrare quella aperta** o **chiudere le altre e aprire**: due copie che comandano le stesse luci le
farebbero sfarfallare. Con l'avvio automatico, se è già aperto non fa nulla.

## Avvio con il computer
*Schermo → Avvia con il computer*: all'accensione OpenAmbient parte ridotto a icona e riprende l'ultimo profilo.
Se OpenRGB, iCUE o Synapse partono dopo, le loro luci vengono ricollegate da sole.

**Effetto arcobaleno mentre il PC si accende?** Finché nessun programma è avviato, la scheda madre e i controller
ARGB mostrano il loro effetto predefinito (di solito arcobaleno). Per cambiarlo: in OpenRGB seleziona il dispositivo
(es. la scheda madre ASUS), scegli *Static* con il colore che preferisci (o nero) e premi **Save To Device**: il
controller lo ricorda all'accensione. Nelle *Settings* di OpenRGB attiva anche *Start at login*, *Start minimized*
e *Start server*.

## Mappa della stanza
La scheda *Mappa* mostra il monitor visto di fronte: trascina ogni luce dove si trova davvero (a sinistra, a destra,
sopra, sotto, vicino al bordo, o nel riquadro *tutto lo schermo*). La posizione sceglie la zona dello schermo che la
luce segue, e i pallini mostrano il colore dal vivo.

## Icona vicino all'orologio (Windows)
Chiudendo la finestra OpenAmbient resta attivo vicino all'orologio: clic destro sull'icona per avviare/fermare,
cambiare profilo, aprire la finestra o uscire. Puoi disattivarlo in *Schermo*.

## Backup e PC nuovo
*Luci → Esporta* salva luci, profili e impostazioni in un file `.json`. Sul PC nuovo (o dopo una reinstallazione)
usa *Luci → Importa*: OpenAmbient si riavvia con tutto come prima. Il file contiene le chiavi di abbinamento
(Hue, Nanoleaf, Home Assistant…), quindi tienilo per te. Su un PC nuovo controlla che le luci abbiano lo stesso
indirizzo IP (🔍 per ricercarle) e che OpenRGB abbia le stesse zone.

## Luci spente quando spegni il PC
Con *Schermo → Spegni le luci quando spegni il PC* (attivo di serie) le luci della stanza e del PC si **spengono in
dissolvenza** (1, 2 o 4 s) quando Windows si spegne o si riavvia. Su Windows puoi spegnerle anche **in standby**,
**quando blocchi il PC (Win+L)** o **quando lo schermo si spegne**: si riaccendono da sole, con l'ultimo profilo,
quando risvegli o sblocchi il PC. Su macOS le luci si spengono quando chiudi l'app o spegni il Mac.

**Il case resta acceso a PC spento?** Molte schede madri continuano ad alimentare i LED anche da spente. Nel BIOS
cerca un'opzione come *illuminazione LED in sospensione/spento* (ASUS: *Advanced → Onboard Devices → RGB LED lighting
when system is in sleep, hibernate or soft off states*) oppure attiva *ErP*.

## Note per macOS
- Al primo uso macOS chiede il permesso **Registrazione schermo** (serve per leggere i colori) e, per il profilo
  Musica, il **Microfono**.
- macOS non permette di registrare direttamente l'audio in uscita: installa il dispositivo virtuale gratuito
  [BlackHole](https://existential.audio/blackhole/) e OpenAmbient lo userà; altrimenti il profilo Musica ascolta dal
  microfono (le luci reagiscono al suono nella stanza).
- Su macOS funzionano tutte le luci di rete, OpenRGB e Corsair iCUE. Razer, Logitech e ASUS Aura sono solo Windows.

## Sicurezza
- Nessuna porta in ascolto permanente, nessun dato inviato su Internet (l'unica richiesta esterna è la ricerca
  dei Bridge Hue su `discovery.meethue.com`).
- Le chiavi degli hub sono salvate cifrate con Windows DPAPI (su macOS nel Portachiavi).
- Certificati autofirmati accettati solo verso indirizzi della rete locale.
- Dipendenze a versioni bloccate; l'eseguibile è costruito da GitHub Actions direttamente da questo codice.
- **OpenRGB:** usa la 1.0 o successiva (le versioni precedenti avevano vulnerabilità gravi nel server di rete),
  lascia il server solo su questo PC e non fargli gestire la RAM DDR5 se la gestisce già un altro programma.
- Non serve avviare OpenAmbient come amministratore.

Segnalazioni di sicurezza: vedi [SECURITY.md](SECURITY.md).

## Licenza
GPL-3.0 — vedi [LICENSE](LICENSE). Software fornito **senza alcuna garanzia**.
Librerie di terze parti: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

