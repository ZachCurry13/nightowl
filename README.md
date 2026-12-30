# NightOwl

A small self-hosted dashboard for an Owlet Smart Sock. It signs in to your Owlet account, saves
each reading (heart rate, oxygen, skin temperature, sleep state, battery, charging, alerts) in a
SQLite file, and shows live values, each night, and trends over days and weeks.

**Read this first**

- Unofficial. Not made or endorsed by Owlet. It uses Owlet's private cloud interface, which can
  change or stop working at any time, and Owlet's terms may not allow third-party access. Use at your own risk.
- **Not a medical device and not a replacement for the Owlet app's alarms.** Alerts are only recorded and shown.
- Built for a trusted home network. The app itself speaks plain http, so never open its port to the internet directly.
  For access from outside, use a VPN, or an https reverse proxy or tunnel in front of it (see **Security** below).
- Status of testing: it has been run on TrueNAS SCALE with real nights from one sock. The numbers have not been
  compared with medical equipment, and other hosts have not been tried. The Docker image is built by GitHub Actions, and each build is
  started once and has to answer before it is published.
  The sock also sends a `bp` value (maybe body position) that Owlet does not explain. You can name its
  codes yourself in Settings, Device, or let a camera work out what they mean (see **Camera**).
  Sleep-state names (awake, light, deep) are unverified guesses kept in one place, `src/nightowl/stats.py`.

## Settings

All settings are environment variables (see `.env.example`). Credentials are never logged or written
into the image.

| Name | Meaning | Default |
|---|---|---|
| `OWLET_EMAIL`, `OWLET_PASSWORD` | Your Owlet account (email and password; "Sign in with Apple/Google" accounts have no password) | required |
| `OWLET_REGION` | `world` (US and most countries) or `europe` | `world` |
| `POLL_SECONDS` | How often to read, 30 to 600 | `60` |
| `NIGHTOWL_USERNAME`, `NIGHTOWL_PASSWORD` | The first sign-in for the dashboard. It can let others in (Settings, Access). Without it the dashboard stays locked | required |
| `TZ` | Your time zone. A "night" runs noon to noon in this zone | `UTC` |
| `PORT` | Dashboard port inside the container | `8080` |
| `BACKFILL` | `on` imports Owlet's stored past readings once; `off` skips it | `on` |
| `NIGHTOWL_HTTPS` | Set to `on` only when people reach the app over https (through a proxy or tunnel). Marks the sign-in cookie Secure and sends HSTS | off |
| `NIGHTOWL_TRUST_PROXY` | Set to `on` only when a reverse proxy or tunnel is the only way in. Then the client address comes from `CF-Connecting-IP` or the last `X-Forwarded-For` entry, which the lockout needs | off |
| `NIGHTOWL_SESSION_DAYS` | How long a sign-in lasts, 1 to 90 | 30 |
| `OWLET_SOCK` | Which sock on the Owlet account to follow, counting from 1 | 1 |
| `NIGHTOWL_MQTT_HOST` | Broker on your own network for Home Assistant (also `_PORT`, `_USER`, `_PASSWORD`, `_PREFIX`); empty means off | empty |
| `BACKFILL_SINCE` | Optional date like `2026-08-01`; nothing older is imported | as far back as Owlet has data |
| `NIGHTOWL_THEME` | Look of the dashboard; a file name in `themes/` without `.css` | `night` |

Two mounted folders, both writable by the container user:

- `/data` holds `nightowl.db`, the readings. Back this folder up to keep your history.
- `/config` holds `tokens.json`, the remembered Owlet login (mode 0600). Delete it to force a fresh sign-in. The key for phone notifications (`vapid.pem`)
  and, with a Nest thermostat, Google's permission (`nest.json`, mode 0600) are kept there too.

No cache folder is needed. Nothing important lives only inside the container.

## How it polls

It reads every `POLL_SECONDS` and tells the base station a client is watching (needed for it to upload).
Errors slow it down (wait doubles up to 15 minutes, with jitter, and follows "slow down" replies). If Owlet
rejects the login it stops signing in for an hour, so a typo cannot get the account locked. Readings older
than 2 minutes or without a cloud timestamp are not saved. Each cloud reading is saved once.

## Past readings (one-time import)

On first start NightOwl also asks Owlet for its stored history and imports it, read-only, 100 values per
request, one second apart, with a hard limit per start. It resumes where it stopped and runs only once per database.
Limits, from one real account: the history is sparse (about 540 values over a month, dense only while the sock
was actively measuring), so imported nights are partial and are not a replacement for the Owlet app's nightly
charts. Alerts are not part of the history, so imported rows show none. How far back it goes was not established.
Imported rows are marked `history` in the database; live rows are never overwritten.

## Security

What the app does: the dashboard needs a sign-in (a random session cookie that scripts cannot read and other sites cannot send),
five wrong passwords lock that address for 15 minutes (and a spread-out guessing attack slows everyone down), the password check
takes the same time whichever part is wrong, sessions can be ended on the server (Sign out), a changed `NIGHTOWL_PASSWORD`
signs everyone out, only hashes of session cookies and share-link codes are kept, pages send strict security headers (no inline scripts,
no framing, no referrer), changes must come from the app's own page, and request sizes are capped. The Owlet login and the first
sign-in are read from environment variables only. Of the passwords of people you add, only a salted, slow hash (scrypt) is kept, and an
invitation works once, for 24 hours. No password is ever logged. Everyone who can sign in sees everything and can change the settings;
only the first sign-in adds or removes people.

To put it online safely:

1. Use a long password (12 or more characters; the app warns if shorter) and do not reuse it.
2. Put an https reverse proxy or tunnel in front, and do **not** forward the app's own port. Set `NIGHTOWL_HTTPS=on` and
   `NIGHTOWL_TRUST_PROXY=on` only once that is the only way in; with trust on and the port still open, anyone could fake an address.
3. A VPN is safer still: nothing is reachable without it.
4. Check from outside: the address should show the NightOwl sign-in page and `/api/status` should answer 401.

Not covered, and not audited: this has had no outside security review or penetration test. The `/healthz` page and the
sign-in page are open by design. The Owlet account itself is out of reach of this app's protections. Anyone with the server's
files or environment can read your settings. Share links are open to anyone who has the link until they expire or you revoke them.

## Speed and saved copies

- **On the server:** finished answers for a night, trends and the month review are kept in memory as ready-to-send text. An entry is reused only while the readings in its time span are unchanged (and the position labels are the same), so a new reading never shows old numbers. Nothing is written to disk; a restart empties it. Measured on 48,000 fake readings: a night took about 66 ms to compute and about 0.7 ms from the cache (server time only, not the network or a real phone).
- **On the wire:** GET responses are compressed (never the response that contains a new share link), and app files are revalidated with a tag, so an update shows at once and an unchanged file costs a tiny 304 answer.
- **Offline copy:** over https the app keeps its own page and script files on the device (Settings, Access, Offline copy of the app; on by default), so when the server or an outside address such as Cloudflare cannot be reached the app opens and shows the last readings it saved, not an error page. It never stores readings or pictures. It is not available on a plain local http address.
- **On the phone:** the Live page keeps a copy of the last status and tonight's chart in the browser. It shows that copy at once, marked "saved copy from ... ago", while fresh data loads, and keeps showing it if the server cannot be reached while the page is open. Over plain http a full reload with the server down shows nothing (the offline copy above needs https). The copy is health data on the phone, so it is erased on Sign out, whenever the server asks for a login, and after 24 hours.

## Camera (optional)

Any camera that gives a picture over HTTP or an RTSP stream works, for example one running Thingino or Wyze's RTSP firmware. In Settings, open the Camera tab: NightOwl looks for ONVIF cameras on your network, you pick one (or type its address), enter the camera's own username and password, and it is added as soon as a picture comes back (Remove camera undoes it). It shows a picture every few seconds (or live video at home, see below) while the card is on screen, and notes movement and loud sound on the night chart. Only short notes are saved, never video, sound or pictures. It is a second pair of eyes, not a replacement for a baby monitor or the Owlet app's alarms.
- **A picture that is not live says so.** When no new picture has come for 20 seconds, it is dimmed and shows how old it is, on Live, in Full screen and in the floating window. A camera that did not answer for half a minute or more leaves a line in the log.
- **Finding cameras by itself needs host networking** (`network_mode: host` in the compose file; on TrueNAS, the app's "host network" option). Without it, type the address. With host networking the app listens on `PORT` directly, and `host.docker.internal` no longer exists, so use `127.0.0.1` or the real address for an AI server on the same machine.
- **Live video at home (off by default):** Settings, Camera, Picture and stream. A phone that reaches NightOwl straight over the home network (opened at the home address, or with **At home, straight to the server** below) gets the camera's own video on Live and in Full screen instead of a picture every few seconds, two phones at most. The page says "Live" only while it really is; when the video stops, freezes or falls behind, the pictures take over and it tries again. Away from home, and through a tunnel or reverse proxy, you get pictures: the terms of Cloudflare's normal plans do not allow video. The video is passed on as the camera sends it, so it needs H.264 (a camera that sends H.265 keeps the pictures) and `ffmpeg`. It was only tried with a pretend camera.
- **Check the baby's position** is off by default. Every couple of minutes it sends a picture to the AI server you chose (on your own network only) and notes one word: back, stomach, side, moving or empty. It needs a model that can read pictures. The card lists a few small ones and installs the one you pick on your AI server; to be quick, a model needs its size plus about 1.5 GB of free graphics memory. The list is written by hand and shows its date. None of them was measured on a crib at night: **Compare on this picture** asks every installed one about the same picture, so you can see which is right with your camera.
- **The camera teaches the sock.** Each time the camera's AI says how the baby lies, NightOwl notes which position code the sock shows at that moment, for the left and the right foot apart. **Is this right?** shows you the picture and takes your answer. When at least 20 checks from 2 nights agree well enough, and you have looked at three of the AI's answers of that kind and found them right, **Use this** gives the code its name (three answers of your own that agree are enough too). From then on Live and the Night page say the position going by the sock alone, also while the camera is off. Nothing is named by itself. The limits are first guesses, and nobody has tried this with a real baby yet; it is a hint, not a way to check that a baby lies safely.
- **Movement** comes from the camera's own motion events (ONVIF, using the camera's stream login) when it offers them, and from comparing pictures when it does not. The card says which. Events are not checked against a real camera yet; if they fail, the picture comparison takes over by itself. The camera's clock should be right, because the ONVIF login includes the time.
- **Smaller stream** is a switch in Settings, Camera (off by default). It pulls the camera's other, smaller stream, which is lighter on the camera and its Wi-Fi but lower resolution, so a zoomed-in picture is blockier. It is not measured how much lighter it is. It works when the camera lists a second stream over ONVIF.
- **Zoom** is on the page: Zoom in, then drag the picture to the baby (on a touch screen press Move picture first, so a finger on the picture still scrolls the page). The view is remembered. The camera and server are not touched, so it is just a crop.
- **Full screen** shows the picture with one see-through panel of numbers; what shows is chosen in Settings, Camera. Drag the picture to put the baby in the middle, pinch (or turn the mouse wheel) to zoom, double-tap a spot to center it; a phone held upright and one held sideways are remembered apart. The screen stays on while it is open. **Night** opens a dim screen to sleep next to, with the same part of the picture, the sock's numbers and the sound lights (the "With camera" look of the Bedside screen). **Float over apps** shows the same in a small window over other apps, where the browser can do that (Chrome on Android and on computers; not Firefox). It is not checked on a real phone.
- **Listen** plays the camera's sound live, a few seconds behind, for two phones at most. It starts again by itself after a hiccup; if it cannot, it beeps and says that you are not listening any more. It needs a camera stream with sound and ffmpeg. It is not checked over a tunnel such as Cloudflare, whose rules may not allow audio; with **At home, straight to the server** it does not go through the tunnel while you are home.
- **Sound meter (off by default):** five lights that follow the camera's sound while a page is open. One green light means it is listening and quiet; no light means there is no sound to measure. The levels are untested first guesses.
- **Crying detection (off by default):** a small sound model (YAMNet, Apache-2.0, included in the image) scores the camera's sound on this computer. Crying puts a red dot on the night chart, a face over the picture and, if switched on, a message on your phone (one every 10 minutes at most, also in quiet hours). The sound is never saved or sent anywhere. It was measured on 40 clips from 18 public recordings of crying babies and 160 clips of other home sounds, in a camera's telephone-quality sound: at the default limit of 30 it caught about 9 in 10 three-second listens with crying at normal loudness (7 in 10 from far away) and wrongly flagged about 4 in 100 listens of other sounds, mostly cats, creaking doors and laughing. Crying that is soft at the camera is often missed (the test button in Settings says when it is), and a noise-like nursery sound playing near the camera hides crying: one as loud as the crying hid nearly all of it. Not measured with a real camera in a real nursery, and it never replaces listening yourself.
- For all of these the camera is asked for its sound only, not its video, which is far less work for it.
- **Webhook** is off until you enter an address on your own network. When two checks in a row agree that a baby is in the crib (or that it is empty), NightOwl sends `baby_in_crib` or `crib_empty` there, with an optional key in an `X-API-KEY` header. The message carries no health values. Whether a given system (such as a UniFi alarm trigger) accepts it has not been tried.
- Movement and sound need `ffmpeg` (included in the image). The movement and loudness limits are untested first guesses.
- The camera's password is stored in NightOwl's database file. Back it up and share it like any other secret.

## Signal test, nights and problem reports

- **Signal tab:** put the base station in a spot, name it ("Living room", "Nursery"), pick 5 to 60 minutes and start. NightOwl polls every 30 seconds during the test and scores the spot by dropouts (gaps over 2 minutes), coverage, and the sock's signal number. The signal number's scale is not verified, so dropouts count first. A test needs 80% coverage to count. Spots are compared once there are two.
- **Night tab extras:** restlessness (movement), skin temperature in °F, a shaded usual heart-rate range from the previous 14 nights, sleep between wakings with the longest stretch and when it was (a stretch ends at a waking of 3 minutes or more, or when the sock gave no sleep reading for more than 5 minutes, because nobody knows whether the baby slept then), and body position once codes have names. Your own notes and the camera's are marks on the chart, each kind in its own row. Scrolling past the chart never draws on it: tap it, or drag sideways, to pick a moment, step to the exact minute with the arrows under it, and ✕ shows the whole chart again. Trends adds bedtime and wake time.
- **Body position:** the sock reports a code `bp`; Owlet does not say what it means. Settings, Device suggests which code means "back" from the first 10 minutes of sleep (if the baby is always put down on the back) and lets you label codes for both feet at once; a camera can work them out for each foot (see **Camera**). Which foot it is goes by the date (odd days left, even days right) unless you note it on Live or on the night. Real data so far: code 7 appears while the sock is off, so label it "off".
- **Bedside button:** a black screen with the items you pick, made to be glanced at in a dark room and gentle on an OLED phone. Tap it for Settings: four looks (Night, Nap, Cover screen, which is used on its own on a small, nearly square screen, and With camera, which the Night button of the full-screen camera opens), a color (red, amber, green or blue), brightness, dimming when nothing changes, rotating the picture sideways (even when the phone's auto-rotate is off, or "long side, always"), a quiet mode that shows only the sleep level (and, if you like, the clock) until you tap, text size, 24-hour clock, sleep-level text colored by state, a dimmed clock, a live preview, a burn-in check, and for each item (camera picture, sleep level, time in this level, heart rate and oxygen, sound lights, last awake, monitoring time and wakings, skin, clock) on or off, a size and an order. The picture drifts a few pixels every 30 seconds so no pixel stays lit in one spot, and an alert (sock off, low battery, no readings) shows as its own bright line while the rest of the screen keeps your brightness. Choices are saved on that phone, or with your sign-in (Settings, Access). The screen stays on while it is open: over https the browser has a switch for that, and on a plain http address a black video that you cannot see does it (not checked on a real phone yet). Keep the phone plugged in. A Full screen setting (on by default) asks the browser to hide its own bars; phones that do not allow it keep them. Reduces burn-in risk, does not remove it.
- **Problem reports:** press **Report a problem** (More menu on a phone, the warning icon on a computer), add a note, and press **Copy report**, then paste it to Claude. The report holds the app version and status, counts, the last 60 log lines (secrets scrubbed, no readings), and the page's details (tab, browser, screen size, last few script errors). Over plain http a browser may refuse to copy, so the text is shown selected to copy by hand. Settings, Access lists reports to copy again, download, or clear once fixed. Five failed polls in a row open a report automatically (one open report per kind, with a counter). Nothing is sent anywhere by the app.

- **Month in review (Review tab):** swipeable cards for one calendar month: average night, longest and shortest, heart rate against last month, lowest oxygen, bedtime and wake time, calmest and toughest nights. Only nights with at least an hour of readings count, and a month with fewer than three such nights gets no review. Imported history is sparse, so early months may be thin.
- **Share links:** press Share on a review or on a night. The link opens a frozen, read-only copy with no login, and reaches nothing else (a shared night leaves out position codes and signal values). Pick 1, 7 or 30 days, or never. Only a hash of the secret code is stored, so copy the link when it is made; revoke any link from the Review tab. Links work for whoever can reach the server (home network or VPN). For sharing outside, put an https reverse proxy in front and expose only paths starting with `/s/`. Pages are marked no-index, and repeated wrong codes are blocked for a while (the counter resets when the app restarts).

Not built yet: importing Owlet's own nightly summaries (format unknown) and a local AI recap (off until it can be checked on real data).

## Access keys (let Claude read diagnostics)

In Settings, Access, **Access keys** makes a key you can hand to Claude (or anyone you trust). The key is shown once; the app keeps only a hash. Each key has a name, an expiry (1, 7, 30 or 90 days) and can be revoked at any time.

A key works only on three read-style addresses, sent as `Authorization: Bearer <key>`:

- `GET /api/access/diagnostics` (always): app version and status, settings without secrets, counts, signal tests, recent scrubbed log lines, open problem reports.
- `GET /api/access/summaries?days=30` (only if ticked): one summary per night. This is health data, so it is off by default. Minute-by-minute readings are never returned.
- `POST /api/access/reports/<id>/clear` (only if ticked): closes a report after it is fixed.

A key cannot sign in, open the dashboard, make keys or share links, or change settings. Wrong keys count toward the same lockout as wrong passwords. A key sent over plain http can be read by anyone on the network path, so use keys on your home network or over https. Not independently security-reviewed.

## Compare to typical for the age (optional)

Off by default. In Settings, Insights, switch on **Compare to typical**, enter the birthdate, and the Night page shows last night's average sleeping heart rate and oxygen next to published usual ranges for the age. The birthdate is kept only in this server's own database: it is never in a report, share link or access-key output, and never sent to the AI.

This is a rough guide, not medical advice, and the sock's numbers are not clinical readings. The ranges are a short hand-entered table (see `src/nightowl/norms.py`, with the date it was looked up and its sources). Heart-rate ranges come from a pediatric vital-signs table that was not checked against the original manual; the oxygen range is a general guide because no per-age table was found. It does not compare to other NightOwl users: there is no shared server.

**Optional plain-words explanation, with guided setup:** in Settings, Insights, **AI setup** finds an [Ollama](https://ollama.com) server on your own network (it tries `ollama`, `host.docker.internal`, `127.0.0.1` and the container's gateway on ports 11434 and 30068, or an address you type), lists the models it has, marks which suggested models fit its graphics card (a model needs its file size plus about 1.5 GB spare to run fast), installs one with a progress bar after you confirm the download, runs a tiny **Test**, and offers **Check on my nights**, which runs the explanation on up to three real recent nights and flags invented numbers, empty or long answers, and a missing doctor mention. Then tick the AI box in the comparison card. Only age in months, the averages and the ranges are sent; the app refuses addresses outside your own network. `NIGHTOWL_OLLAMA_URL` and `NIGHTOWL_OLLAMA_MODEL` still work as a starting choice; what you pick in the app wins.

**Model update check:** with a model chosen, **Check for a newer version** asks Ollama's public model library (`registry.ollama.ai`) whether a newer version exists; only the model's name leaves your network. Nothing updates by itself. **Update (keeps a copy)** first copies the current version under a second name (`<model>-nightowl-backup`), downloads the newer one, then runs **Check on my nights** automatically. **Go back to ...** switches to the kept copy. The copy uses disk only for what changed and is never deleted by NightOwl.

What this does not do: it never swaps or updates models by itself, the suggested-model list is hand-written (reviewed 2026-09-24, sizes not rechecked), and the checks catch only the mistakes listed, so read the answers yourself. It was tried against one real 7B model on made-up nights only.

## Owlet summaries and body position (for diagnosing)

These read-only extras appear in `GET /api/access/diagnostics`:

- `owlet_properties`: the names, types, sizes and (for JSON text) key names of everything the sock's cloud account exposes, never values. It is recorded while polling. Its purpose is to learn whether Owlet's own nightly summaries are reachable at all; they are not imported yet because their format is unknown.
- `body_position`: for each `bp` code, how often a heart rate is present, average heart rate and movement, and how often asleep, plus which codes show first at the start of the night. Totals only, no readings. This is the evidence for naming the codes. It also lists the names in use for each foot and what the camera's checks say about each code. A name is only used after someone set it (Settings, Device) or pressed **Use this** (Settings, Camera).

## Which version am I on?

The page footer shows `NightOwl <version>` once Live has loaded. A phone's installed copy can lag the server: close and reopen the app (or pull to refresh) after updating.

## Notes, changes, nudges, export, MQTT, more than one sock

- **Night notes:** on the Night page, tap tags (teething, sick, travel, and so on) and add a note. Tagged nights are listed on Trends, and notes appear in access-key diagnostics.
- **Sharing with Claude:** a key with the "summaries" permission can also read the rhythm and week-versus-week results at `/api/access/rhythm` (patterns only, no readings), next to nightly totals at `/api/access/summaries`.
- **Sleep and feeding rhythm:** on Trends, when the baby usually falls asleep, the usual times of waking in the night (the likely feeding times), wake-ups per night, and the longest unbroken sleep (the same rule as on the Night tab), over the last 14 days. A wake-up is 10 or more minutes awake between two sleeps, taken from the sock's own awake/asleep reading, so it is a guess; compare it with nights you remember. Needs 4 nights with enough data.
- **What changed this week:** on Trends, the last seven nights against the seven before (bedtime, time asleep, heart rate, oxygen). Needs at least three nights with enough data in each week. Not medical advice.
- **Updates show at once:** page files are served from a per-release address (`/static/v/<version>/`), so a cache in front of the app (browser or a CDN such as Cloudflare) cannot keep showing old screens. An open page also checks every 5 minutes and when you return to it, and shows "A new version is available" with a Reload button.
- **Settings page:** sections for Device, Alerts, Sound, Camera, Insights, Data and Access. Cards are collapsed with a one-line status; tap to open (one at a time). Save buttons stay off until you change something, long help text opens with "More", the section bar stays visible, a green or red dot marks a section that is on or needs a look, and revoke buttons sit in a marked Danger zone.
- **Alerts and phone notifications (off by default):** Settings, Alerts. Switch on the alert rules (low sock battery while not charging, no readings, a sock that came off, Owlet rejecting the login). Each alert goes in the bell at the top and to every phone you turned on under **Phone notifications**, which uses standard Web Push (VAPID, encrypted per phone, no outside account). It needs the https:// address; on iPhone, add NightOwl to the Home Screen first. The server's key is made on first use in the config folder (`vapid.pem`) and never leaves it; phones may only register with the browsers' own push services. An optional ntfy-style address still works too. Urgent ones are sent so that they wake a phone lying idle; whether they do depends on the phone's own settings. Messages hold no health values. It never replaces the Owlet app's alarms.
- **Your data:** Settings, Data. Download readings as CSV, download a full database backup (it holds your notes, settings, and the hashes of share links and keys, so keep it private), or add readings from a CSV (existing times are kept, nothing is replaced). To restore a backup, stop the app and replace `nightowl.db` in the data folder.
- **Skin temperature check:** Settings, Device. With the sock on, enter a thermometer reading in °F; the app shows which unit makes the sock's number match and lets you pick it.
- **Picture card:** Review, Save as picture downloads the month as an image.
- **Home Assistant / MQTT (off unless set):** set `NIGHTOWL_MQTT_HOST` (a broker on your own network; other addresses are refused), optionally `NIGHTOWL_MQTT_PORT`, `NIGHTOWL_MQTT_USER`, `NIGHTOWL_MQTT_PASSWORD`, `NIGHTOWL_MQTT_PREFIX`. Each new reading is published as JSON to `<prefix>/state`, and Home Assistant sensors are announced by auto-discovery. Plain unencrypted MQTT only. Live health values go to your broker, so keep it private.
- **Nursery sound (off by default):** Settings, Sound. Plays a calm sound on a Cast speaker (Google Home, Nest). You choose the start (after a while asleep, when the sock goes on, or at a set time), an optional start window, and the stop (a time limit of up to 14 hours, a clock time, the sock going back on the charger, or waking up). The Night page lists when it played. The default start is: after a set number of minutes asleep with good readings (default 10). You type the speaker's address and the address the speaker uses to reach NightOwl; both must be on your own network, and nothing is searched for. The sound is served at `/sound/<secret>/<file>`, open only to whoever has the secret in the address, and only for the sound files. The volume is set to your cap (default 30%, at most 60%) each time the sound starts and is never raised. It stops after a timer (default 60 minutes) and optionally on waking up; if someone stops it on the speaker, it stays off until the next time asleep. A Test button plays for 10 seconds. Sounds: white, pink and brown noise, fan hum, ocean, rain and heartbeat are made by the app (rain and ocean are simple imitations, not recordings), or upload your own wav, mp3, ogg or m4a file (up to 25 MB). **Free sounds:** a short list of real field recordings (a stream and a water trickle) from Wikimedia Commons, downloaded only when you tap Get; nothing is bundled in the app. The sound only starts when NightOwl is fairly sure of sleep: the sock says asleep, there is almost no movement, the heart rate is clearly below the usual awake rate, and readings are steady for the whole wait; any doubt counts as awake. Only CC0 and CC BY files are listed, each shown with its author, license and source link, and the list shows the date it was checked by hand. A download is limited to the Wikimedia host, 60 MB and a timeout, must really be a WAV, and is turned into one quiet mono loop of about ten minutes (about 30 MB on disk each; Remove deletes it); the original is not kept. Files can move, and then the download says so. Keep the speaker away from the crib and check the loudness with a sound-meter app; aim under about 50 dB. It never replaces the Owlet app's alarms.
- **Events to other apps (off by default):** Settings, Alerts. NightOwl calls a web address with a short JSON message (`source`, `event`, `time`) when the baby falls asleep or wakes (after 3 minutes in the new state) or an alert fires, each with its own switch. No readings are sent. A "dim red light" option adds `"hint": "dim_red_light"` to the wake-up message so a Home Assistant webhook automation can turn on a night light. MQTT now also announces an "Asleep" on/off sensor.
- **Quiet hours and morning summary:** Settings, Alerts. Quiet hours hold back phone messages such as a low battery until they end; crying, a sock that came off or went quiet, warm skin and a rejected login still come through, and the bell keeps everything. The morning summary is one message a day, "Last night's summary is ready.", with no numbers in it.
- **Automatic backup (off by default):** Settings, Data. One database backup a day in a `backups` folder inside the data folder, keeping the newest few (default 7). Files are mode 0600 but hold everything, so keep the folder private.
- **Own sign-ins:** Settings, Access, People. **Add a person** makes a link that works once, for 24 hours; whoever opens it picks a name and a password. Everyone sees the same baby and the same nights and can change the settings. How the screens look (camera zoom, full-screen choices, Bedside looks, colors) then follows the name: the same on every phone, and at the home and the outside address. For the first sign-in that is a switch (**Save them with my sign-in**), off at first, because with one name on two phones each would change the other. Removing a person signs them out at once and stops notifications on their phones.
- **Room temperature:** Settings, Alerts takes the nursery's usual temperature, typed by hand, and the Night page a different one for one night. With a Nest thermostat NightOwl can show what it measures instead, always marked "at the thermostat": [how to set it up](docs/nest-thermostat.md). That is off by default, needs a Google project of your own (US$5 once, paid to Google) and was not tried with a real thermostat yet.
- **Stay signed in:** Settings, Access. On by default: sign-ins survive an update or restart for the chosen number of days (only hashes are saved). Changing `NIGHTOWL_PASSWORD` signs everyone out. A button there ends all sign-ins at once, or only your own if someone else let you in.
- **More than one sock:** `OWLET_SOCK=2` follows the second sock on the Owlet account (default 1). The app still follows one sock at a time; to watch two babies, run two copies, each with its own data folder.

## Run with Docker Compose

```
cp .env.example .env     # then edit it
mkdir config data && sudo chown 1000:1000 config data   # or the PUID:PGID you set
docker compose up -d
```

Open `http://<host>:8080`. `/healthz` answers `ok` without a login.

## TrueNAS SCALE (menu names vary by version)

The image is published to GitHub's container registry as `ghcr.io/zachcurry13/nightowl:0.41.0`.

1. Nothing to build: the compose file already points at the published image.
   (To build it yourself instead: `docker build -t nightowl:0.41.0 .`, `docker save nightowl:0.41.0 | gzip > nightowl.tar.gz`,
   copy it to the NAS, `docker load < nightowl.tar.gz`, and change `image:` to `nightowl:0.41.0`.)
2. Check that the image can be pulled before continuing.
3. Create two folders (datasets) for `/config` and `/data` and give your chosen user and group write access
   (TrueNAS docs use `568:568`, the `apps` user). Do not open the folder to everyone.
4. Apps, Discover Apps, Custom App, install via YAML. Paste `docker-compose.yml`, replace the
   `${...}` values, and point the two volumes at your folder paths. Keep the pinned tag: `latest` moves to each new release, but some hosts do not re-pull it.

If the folder is not writable, the log names the folder and user, and NightOwl keeps running read-only.

## Use it like an app (no https needed)

Chrome only shows its "Install app" button on https or `localhost`, so on plain http you have options
(from memory of Chrome's menus; not tested here):

- Desktop Chrome: menu, Cast, save and share, "Install page as app" (or "Create shortcut" with "Open as window").
- Android Chrome: menu, "Add to Home screen".
- To get the real Install button over http: open `chrome://flags/#unsafely-treat-insecure-origin-as-secure`,
  add your NightOwl address (for example `http://<host>:8080`), enable it and relaunch. This is per device and
  relaxes Chrome's check for that one address only.

## Updating

Containers do not update themselves. Build or pull the new pinned tag and recreate the container.
Keep your `/data` and `/config` folders and back up `/data` first (Settings, Data, **Back up now**); there are no database migrations yet.

NightOwl records the sock's reading once a minute while it runs, so every restart leaves a gap of about one to three minutes that nothing can fill: Owlet's own history is too sparse to repair it (a few values a night). To lose as little as possible, update right after a feed or in a quiet stretch, update once instead of several times in a row, and use a normal restart, not a power pull. The Night page lists missing stretches and marks the ones where NightOwl restarted.

## Troubleshooting

- "login_rejected": Owlet refused the email or password. Fix `.env`, restart. It waits an hour between tries.
- "stale": Owlet has no recent reading. Sock off, base station unplugged, or the sock is charging.
- Heart rate and oxygen are empty while the sock is charging or not worn. That is normal.

## Development

```
python3 -m venv .venv && .venv/bin/pip install --only-binary=:all: -r requirements.txt
PYTHONPATH=src .venv/bin/python -m unittest discover -s tests -t .
```

Tests use fakes, a pretend camera and an in-memory database on this computer only; none touch the network. With `ffmpeg` and `node` installed they also play the pretend camera's stream and run the page's own scripts; without them those tests are skipped. `scripts/owlet_check.py` signs in once
and prints one reading (needs your credentials, run it by hand, do not loop it).

## Credits

`src/owletapi/` is vendored, unmodified, from the idomp/owlet repository (MIT, see `src/owletapi/LICENSE`),
itself continuing lucasvollebergh's and ryanbdclark's pyowletapi. It contains Owlet's app identifiers as
published upstream (the same ones Owlet's own app uses; they are not your secrets). NightOwl is a separate project.

## License

MIT, see `LICENSE`.

## At home, straight to the server

If you open NightOwl at an outside address (a tunnel or a proxy), everything takes a detour over the internet, also while you are at home. Settings, Access, **At home, straight to the server** avoids that. Enter the server's address at home once, then press **Try it on this phone** on each phone; the browser asks once whether the page may reach devices on your network. From then on the phone finds out by itself whether it is at home. At home, numbers, pictures, sound and live video come straight from the server; away from home everything goes the usual way. You stay at one address with one sign-in. Changes and settings always go the usual way.

- It needs Chrome 142 or newer. A browser that is built on the same version should work too, but its own version number is a different one, and none was checked. Other browsers do not let a secure page ask a plain http address.
- The page first checks that it is really your server that answers at home, and only then uses a pass. The pass opens a few read-only addresses, ends with your sign-in, and is accepted only straight over the home network. As with every plain http address, someone on your home network could read along.
- It was tried on one computer with a pretend tunnel, not on a phone in a real home network yet. Where it does not work, the card offers an older way: a bar with the home address, kept on that device.

Doing the same with your router and a reverse proxy, for every browser: [docs/local-access-split-dns.md](docs/local-access-split-dns.md).
