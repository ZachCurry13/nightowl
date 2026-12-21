# What a Thingino camera can tell NightOwl

Scope: one Wyze Cam v3 (T31X, GC2053 sensor) on a Thingino master build from
mid-December 2026, using the Raptor streamer with on-camera detection. Everything
here was read from the camera (files, commands, the ONVIF settings). Nothing is wired
into NightOwl yet, and most items were read once, not watched over time.
Status words: READ = seen on the camera. UNTESTED = from docs or code, not tried.

NightOwl is a baby-monitor dashboard (Owlet readings plus an optional camera card).
It is not a medical device, and nothing here changes that.

## Four ways to reach the camera

| Way | Login | Good for | Caution |
|---|---|---|---|
| Video stream (RTSP) | stream login, digest | picture, sound | NightOwl already uses it through ffmpeg |
| ONVIF (HTTP, port 80) | same login as the stream, **digest only** (no plain Basic) | motion and detection events, device info, imaging | needs a client that does digest login |
| Camera web pages (`/x/...`) | the camera's **web** login (root), session based | snapshots, JSON status pages | a different login from the stream; NightOwl 0.27.1 no longer stops on it |
| SSH | key | every value below | gives full control of the camera: do not give NightOwl's container an SSH key |

After a flash the stream and ONVIF login is reset to the project default.
Prefer ONVIF, the stream, camera-to-NightOwl webhooks and MQTT over SSH.

## Signals, and what NightOwl could do with each

| Signal | How to read it | Example (READ) | Use in NightOwl | Caveats |
|---|---|---|---|---|
| **Motion event** | ONVIF topics `VideoSource/MotionAlarm` and `RuleEngine/CellMotionDetector/Motion`; or file `/run/motion/motion_alarm` | present about 6 s during a walk-past | Instead of comparing pictures itself, react to the camera's own motion event. Less work, quicker. | Sensitivity set to the lowest. Pulled by polling, or pushed by webhook (below). |
| **Person / vehicle events** | ONVIF `RuleEngine/MyRuleDetector/PeopleDetect`, `VehicleDetect`; detector classes: person, bicycle, car, motorcycle | detector running, about 1 check per second | "Someone is at the crib" vs "nobody". | UNTESTED on a baby lying down. The model may not detect that. Do not rely on it for safety. |
| **Room brightness (proxy)** | `raptorctl rvd get-exposure`, or `/proc/jz/isp/isp-m0` | `exposure_us` 32844, `total_gain` 4288, `ae_luma` 80 (daylight room) | Chart room light over a night (lights on, nightlight, sunrise) next to sleep data. Know when the picture is too dark for the position check. | Auto-exposure numbers, **not lux**. No separate light sensor was found. Needs calibrating, and SSH or an untested ONVIF imaging call. |
| **Day / night mode** | `/proc/jz/isp/isp-m0` line `ISP Runing Mode` | `Day` | Know when the picture is infrared grayscale, so skip colour-based checks. | READ once, in daylight. |
| **Infrared light state** | `light ir850 read`, `light ir940 read` | `0` (off) | Same as above. | The model has no white light (`light white` says no pin). |
| **Wi-Fi signal** | `/proc/net/wireless` | link 63, level 41 | Warn "camera link is weak" before video gets choppy. | Units not confirmed. Slow video was seen earlier. |
| **Health** | `raptorctl cpu`, `raptorctl memory`, `uptime`; web `json-system-usage.cgi` | video encoder 37% CPU, about 40 MB RAM free | A "camera health" row in Settings, Camera; an unexpected restart shows as low uptime. | Detection loads a one-core chip. |
| **Camera version** | ONVIF `GetDeviceInformation`, `/etc/os-release` | build id with a date | Show it in Settings, Camera; notice a reflash (the login resets). | Build id only. |
| **Sound** | stream audio (AAC, 16 kHz) | microphone on | Already used for Listen. A level reading can come from ffmpeg's volume check. | No camera-side sound detection was found. Protect did not play it (unsolved). |
| **Storage failure** | ONVIF `Device/HardwareFailure/StorageFailure` | topic present | Optional warning if an SD card is used. | SD recording is off. |

## What NightOwl could ask the camera to do

- **Push alerts to NightOwl.** The camera can send events by webhook (`send2webhook`),
  MQTT (`send2mqtt`, `ha-mqtt-pubd`), Telegram, ntfy, email and others.
  A webhook straight to NightOwl would be quicker than polling. UNTESTED. NightOwl has
  a `hook` setting and its own MQTT option for Home Assistant, which fits the MQTT route.
- **Talk to the room.** ONVIF audio output is on and the stream offers a return audio
  channel (PCMU/PCMA). UNTESTED.
- **Privacy mode, image settings, light control** (`raptorctl rvd set-brightness`,
  `set-antiflicker`, `light ir850 on`). SSH only unless ONVIF imaging is used. UNTESTED.
- **Zoom.** The camera can crop in its video chip (`rvd set-zoom`), but NightOwl's
  own crop on the page already covers this.

## Other things the camera offers (not needed now)

ONVIF services: device, media, media2, events, imaging, deviceio and a PTZ service
(this model has no motors, so PTZ is probably empty). Web pages for GPIO, WireGuard,
time-lapse, sensor info and diagnostics. Time-lapse and SD recording exist, but are off.

## Suggested order

1. Let NightOwl use the camera's motion event (or a webhook) instead of comparing pictures.
2. Log the exposure numbers each minute, so a night's light curve sits beside the sleep data.
3. Add Wi-Fi and uptime to Settings, Camera as a camera health row.

## Not verified

- No event was received by NightOwl, a webhook or MQTT. Only the camera side was read.
- The ONVIF imaging service was not called (it needs the login, which I do not type in).
- Brightness numbers were read in a lit room only. Night and infrared values are unknown.
- Whether the detector sees a sleeping baby: not tried.
- Values come from one camera. Another model or firmware may differ.
