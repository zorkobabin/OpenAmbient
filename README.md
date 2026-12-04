<p align="center"><img src="docs/icon.png" width="110"></p>

<h1 align="center">OpenAmbient</h1>
<p align="center"><b>English</b> · <a href="README.it.md">Italiano</a></p>
<p align="center"><b>Your room lights follow your PC screen and music.</b><br>
A project by <b>Zoran Pavlovic</b> · open source (GPL-3.0) · Windows & macOS</p>

---

OpenAmbient captures the colors on your screen (or your PC audio) and sends them **over your local network** to
the smart lights in your room and to your PC RGB: no cloud, no account.

<p align="center">
  <a href="https://github.com/zorkobabin/OpenAmbient/releases/latest"><b>⬇️ Download OpenAmbient for Windows / macOS</b></a>
</p>

<p align="center">
  <img src="docs/screenshots/lights.png" width="31%" alt="Lights">
  <img src="docs/screenshots/light-settings.png" width="31%" alt="Light settings">
  <img src="docs/screenshots/music.png" width="31%" alt="Music profile">
</p>

## One-click profiles
| | |
|---|---|
| 🎬 **Cinema** | follows the screen, smooth transitions, lower light |
| 🎮 **Gaming** | follows the screen, fast reaction, vivid colors |
| 🎵 **Music** | follows your PC audio: pulses on the bass and changes color |
| 💼 **Work** | steady neutral white light |
| 🌙 **Relax** | steady warm, low light |

In the Music profile you can pick a color palette: **Rainbow, Rave, Concert, Party, Christmas**.

The app is in **English and Italian**: switch at the bottom right (IT / EN).

Every light has its own icon (bulb, ceiling light, floor/desk lamp, light bar, LED strip, fan, RAM, mouse,
keyboard, graphics card, CPU): click a card to open the full menu and choose the icon.

## Color accuracy
- **Color method** (Screen tab): *Dominant* (default) takes the color that prevails in each light's zone, so a
  blue scene with an orange detail stays blue instead of turning into a tint that isn't on screen; *Average*
  blends everything for a softer look. Near-white and grey scenes stay white instead of being forced into a color.
- **Edge zones**: *left/right/top/bottom edge* use only the outer 12% of the screen, like a TV Ambilight —
  ideal for lights placed next to the monitor (e.g. the PC case on the right).
- **Color balance** per light (Advanced): red/green/blue gains to correct the natural tint of each LED brand.
- **Color test** (Screen tab): pure colors full screen, to compare lights and monitor side by side.

## Performance
In *Screen → Performance*: **Light** (low-end PCs and laptops), **Balanced** (recommended), **Maximum**.
When the image is still (desktop, paused game) the app slows down by itself to save CPU.

## Known limits
- Games in *exclusive* fullscreen may capture as black → use *borderless window*.
- Protected video (Netflix, Prime, Disney+ in the browser) captures as black → the lights drop to minimum.
- With Windows HDR on, captured colors can look duller.
- Wi-Fi lights accept a limited number of commands per second (WiZ ~10, Hue Bridge ~10 in total):
  for the snappiest effect use "fast" lights (Govee, WLED, LIFX, PC RGB).

## Supported lights
**Bluetooth:** Lotus Lantern / ELK-BLEDOM LED strips (apps Lotus Lantern, LotusLamp X, duoCo Strip) and Govee lights without *LAN Control* («Govee (Bluetooth)» entry; the newest Govee models with encrypted Bluetooth are not supported yet).
**Network:** WiZ · Govee (LAN) · Philips Hue (Bridge) · IKEA DIRIGERA · Nanoleaf · WLED · LIFX · Yeelight ·
Home Assistant (for Tapo, Matter, Shelly, Zigbee…).
**PC devices:** Razer Chroma (Synapse) · Logitech G (G HUB) · Corsair iCUE (RAM, fans…) · ASUS Aura
(Armoury Crate) · OpenRGB (motherboards, graphics cards, ARGB fans, Strimer…) · be quiet! ARGB coolers and fans
(through the motherboard ARGB header, via OpenRGB).

*Product names are trademarks of their respective owners and are mentioned only to describe compatibility.
OpenAmbient is not affiliated with or endorsed by any of them.*

## Download
| Version | For | How |
|---|---|---|
| **Portable** (recommended) | everyone | download `OpenAmbient-portable.zip` from [Releases](https://github.com/zorkobabin/OpenAmbient/releases/latest), extract it, open `OpenAmbient.exe` |
| **macOS** (Apple Silicon) | Mac users | download `OpenAmbient-macOS.zip` from [Releases](https://github.com/zorkobabin/OpenAmbient/releases/latest), extract it, move `OpenAmbient.app` to Applications. The app isn't notarized: the first time, *right-click → Open* (or *System Settings → Privacy & Security → Open Anyway*) |
| **From source** | tinkerers | install [Python 3.11+](https://www.python.org/downloads/windows/) (tick *Add python.exe to PATH*), download the code (*Code → Download ZIP*), double-click `avvia.bat` |

On macOS from source, double-click `avvia.command` instead (Python from python.org). On Intel Macs use the source version.

The portable version installs nothing. Settings live in `%APPDATA%\OpenAmbient` (on Mac in `~/Library/Application Support/OpenAmbient`): to update, just replace the app folder and your settings are kept. When a new version is out, OpenAmbient tells you with a link to this page (it never downloads or installs anything by itself; you can turn this off in the settings).
Want everything on a USB stick? Create an empty `portable.txt` file next to `OpenAmbient.exe`: settings will then stay in the `data` folder next to it.
You can check the file is the original by comparing its SHA-256 hash with the `.sha256` file in the release.
Windows may warn about an "unknown publisher" because the exe is not code-signed: *More info → Run anyway*.

## What you need
For **room lights** nothing else: the lights just need to be on the same network as the PC.
For **PC devices** you need the manufacturer's software (only for the devices you own):

| Devices | Software to install | What to enable |
|---|---|---|
| Razer (mice, keyboards…) | [Razer Synapse 4 + Chroma](https://www.razer.com/synapse-4) | Chroma Connect / third-party apps on |
| Logitech G | [Logitech G HUB](https://www.logitechg.com/innovation/g-hub.html) | *Allow games & applications to control my lighting* |
| Corsair (RAM, fans, peripherals) | [Corsair iCUE](https://www.corsair.com/s/downloads) | *Settings → Enable SDK* |
| ASUS Aura (motherboard, GPU) | [Armoury Crate](https://www.asus.com/supportonly/Armoury%20Crate/HelpDesk_Download/) | if OpenAmbient sees nothing, use OpenRGB |
| Any other PC RGB (motherboards, graphics cards, ARGB fans, Lian Li Strimer…) | [OpenRGB 1.0 or later](https://openrgb.org/releases.html) | *SDK Server → Start Server* (this PC only) |

**Lotus Lantern strips:** the computer needs Bluetooth; close the app on your phone before connecting (the strip
accepts one connection at a time). Bluetooth is slower than Wi-Fi: up to ~15 color changes per second.

In the network lights' apps, turn on local control: **WiZ** → *Settings → Allow local communication*;
**Govee Home** → light → *LAN Control*; **Yeelight** → *LAN Control*. Hue, IKEA and Nanoleaf are paired from the
app (guided setup with the **+** button).

## Quick start
1. **Open OpenAmbient** and press 🔍: it finds the lights on your network and your PC devices by itself.
   Add anything it misses with **+**.
2. **Test each light** with *TEST* (it flashes red, green, blue) to tell them apart.
3. **Pick a profile** at the top: Cinema, Gaming, Music, Work, Relax. Screen/music sync starts by itself.
4. **Click a card** for its settings: intensity, smoothing, screen zone, icon and, under *Advanced*,
   minimum intensity, behavior on a black screen, different colors per zone.
5. **Start/Stop** with the green button at the top right.

**If the search finds no lights:** right-click `consenti_firewall.bat` → *Run as administrator*. It opens the
firewall **only** for OpenAmbient and **only** on *Private* networks; also make sure your home Wi-Fi is set to
*Private* in Windows.
**If a PC device doesn't show up:** make sure the manufacturer's software is open and the option in the table
above is on, then press *PC diagnostics*.

## Do I need to open OpenRGB first?
OpenRGB must be **running with its SDK server on** for the devices it controls, but the order doesn't matter:
OpenAmbient shows a warning while OpenRGB is closed (with an **Open OpenRGB** button) and the lights connect by
themselves as soon as it's ready. Turn on *Screen → Also open OpenRGB* to have OpenAmbient start it for you.
The same goes for iCUE, Synapse and G HUB.

## Only one copy at a time
If you open OpenAmbient while it's already running (even minimized, or an older version left in the background),
it asks whether to **show the open one** or **close the others and open**: two copies driving the same lights would
make them flicker. When started with the computer it simply stays quiet if it's already open.

## Start with the computer
*Screen → Start with the computer* opens OpenAmbient minimized at login and resumes the last profile you used.
If OpenRGB, iCUE or Synapse start later, their lights are reconnected automatically.

**Rainbow effect while the PC boots?** Before any app is running, the motherboard and ARGB controllers show their
built-in effect (usually rainbow). To change it, in OpenRGB select the device (e.g. the ASUS motherboard), choose
*Static* with the color you like (or black) and press **Save To Device**: the controller remembers it at power-on.
In OpenRGB *Settings* also enable *Start at login*, *Start minimized* and *Start server*.

## Room map
The *Map* tab shows the monitor seen from the front: drag each light to where it really is (left, right, above,
below, close to the edge, or in the *whole screen* box). The position picks the screen zone the light follows, and
the dots show the live color.

## Icon next to the clock (Windows)
Closing the window keeps OpenAmbient running next to the clock: right-click the icon to start/stop, switch profile,
open the window or quit. You can turn this off in *Screen*.

## Backup and new PC
*Lights → Export* saves your lights, profiles and settings to a `.json` file. On the new PC (or after a reinstall)
use *Lights → Import*: OpenAmbient restarts with everything as before. The file contains the pairing keys
(Hue, Nanoleaf, Home Assistant…), so keep it private. On a new PC check that the lights kept the same IP address
(🔍 to search them again) and that OpenRGB has the same zones.

## Lights off when you shut down the PC
With *Screen → Turn off the lights when you shut down the PC* (on by default) the room lights and the PC lights
**fade out** (1, 2 or 4 s) when Windows shuts down or restarts. On Windows you can also turn them off **on sleep**,
**when you lock the PC (Win+L)** or **when the screen turns off**: they come back on by themselves, with the last
profile, when you wake or unlock the PC. On macOS the lights fade out when you quit the app or shut down the Mac.

**Case still lit after shutdown?** Many motherboards keep the RGB headers powered when the PC is off. In the BIOS
look for an option like *LED lighting in sleep/off state* (ASUS: *Advanced → Onboard Devices → RGB LED lighting
when system is in sleep, hibernate or soft off states*) or enable *ErP*.

## macOS notes
- On first use macOS asks for **Screen Recording** permission (needed to read the screen colors) and, for the
  Music profile, **Microphone** permission.
- macOS can't record the computer's audio output directly: install the free virtual device
  [BlackHole](https://existential.audio/blackhole/) and OpenAmbient will use it; otherwise the Music profile
  listens through the microphone (the lights react to the sound in the room).
- Available on macOS: all network lights, OpenRGB and Corsair iCUE. Razer, Logitech and ASUS Aura SDKs are
  Windows-only.

## Security
- No permanently listening ports, no data sent to the internet (the only external request is the Hue Bridge
  lookup on `discovery.meethue.com`).
- Hub keys are stored encrypted with Windows DPAPI (on macOS in the Keychain).
- Self-signed certificates are accepted only for local network addresses.
- Pinned dependency versions; the exe is built by GitHub Actions straight from this code.
- **OpenRGB:** use 1.0 or later (older versions had serious vulnerabilities in their network server), keep its
  server on this PC only, and don't let it control DDR5 RAM if another program already does.
- OpenAmbient doesn't need to run as administrator.

Security reports: see [SECURITY.md](SECURITY.md).

## Contributing
Bug reports, ideas and pull requests are welcome in *Issues*. New translations are easy: add a dictionary to
[`i18n.py`](i18n.py).

## License
GPL-3.0 — see [LICENSE](LICENSE). Provided **without any warranty**.
Third-party libraries: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
