# NightOwl handoff

State as of release 0.41.0. Read this first when picking the project up.

## What exists
Collector for the Owlet Smart Sock plus a local dashboard (Live, Night, Trends, Review, Signal, Settings with Device, Alerts, Sound, Camera, Insights, Data, Access), a camera
(picture, live video at home, movement, sound, crying, position), nursery sound on a Cast speaker, room temperature from a Nest thermostat, phone notifications, share links, own
sign-ins, the short way to the server at home, result cache, phone saved copy and offline copy, problem reports (copy-to-paste), and access keys for reading diagnostics.

## Release
- GitHub Actions runs the tests, builds the image, starts it once and runs the camera tests inside it. It publishes only when a `v*` tag is pushed (or a manual run with publish ticked).
- One branch and one pull request per release; `whatsnew.js`, `__init__.py`, `docker-compose.yml` and the README name the version (a test checks the first two).
- The database only ever gains tables and indexes (`CREATE ... IF NOT EXISTS` in `schema.py`), so older versions can still open it.

## Not verified (tests and the build cannot prove these)
- Real phones: the floating window, full screen, moving the picture with two fingers, the screen staying on at a plain http address, notifications waking an idle phone, the offline copy over https, listening through a tunnel, and the short way at home from an https page (Chrome asks a question there that no test can answer).
- The real camera: its own movement events, how it copes with a steady listen, whether it sends its sound or its video alone, which kind of video it sends and how many connections it takes at once, and every movement, loudness and light limit.
- How well crying detection works with the real camera in a real nursery (it was measured on public recordings, see 0.40.0), and how well the position check works: no model has been tried on a real picture.
- A real Google account and Nest thermostat.
- Meaning of `bp` (the camera can now gather evidence, see 0.41.0), `mrs`, `chg` and the sleep codes; skin temperature unit; how deep Owlet history goes. No outside security review.

## 0.41.0 adds (one release, nine parts)
Checked with tests and by eye in a browser at phone size, with made-up readings and a pretend camera, tunnel, AI server and Google. Nothing in it has met a real phone, camera, model, thermostat or home network.

1. Night graph (`nightchart.js`, `readout.js`)
- A finger that scrolls past it draws nothing. A tap or a sideways drag (from 8 px) picks a moment, and it stays. The bar under the chart has the figures, arrows that step one reading (hold to repeat) and a ✕. Lifting a finger nudges it, so after a drag the moment from 120 ms before counts.
- Every kind of note has its own row with its own title: movement, sound and crying from the camera, and notes by hand on two lines. Camera notes closer than 5 px share one block that gets stronger. A time without a sleep reading is striped, so it does not look like awake. Hours are whole hours. Sounds use `--meter-mid`; in the light theme that was a red that looked like crying, so it is amber there now (this also changes the middle sound lights and the crying face).
2. Full-screen camera (`camfull.js`, `pan.js`, `camfullprefs.js`)
- Drag, pinch or wheel, double-tap to center, arrow keys. The view (`view.tall`, `view.wide` in `nightowl-fullscreen`) says which point of the picture is in the middle, so any spot can get there. Until it is moved, it follows the zoom chosen on Live.
- One panel: numbers and state, sound lights and clock, small print. "The middle" is the middle of what the panel leaves free.
- `awake.js` keeps the screen on, also for the Bedside screen: the browser's wake lock over https, and on plain http a black muted video made from a canvas, behind everything. A playing video keeps the screen on in general; on a real phone this was not tried.
3. Night screen: a fourth Bedside look, "With camera" (`Camera` in `nightowl-bedside-v1`), opened by Night in Full screen (`bedsidecam.js`). It shows the same part of the picture, tinted with the look's text color, and the sound lights.
4. Own sign-ins (`people.py`, `people_routes.py`, `/join`, `peoplecard.js`, `mine.js`; tables `people`, `invites`, `session_people`, `push_people`, `choices`)
- Number 0 is the account from the environment settings. It is in no table, and only it invites and removes. At most 10 people and 5 open links. A link works once, for 24 hours; its secret is behind the `#`, so it is in no log. Passwords: scrypt, checked one at a time.
- Out means out: removing a person, a new password or "sign out everywhere" also ends a video or sound that is running (`auth.may_stay`; it could go on for up to 30 minutes before), and nobody slips in by signing in at that very moment (`auth.welcome`, the lock in `sessions.py`).
- `choices` holds four things per person: camera view, full-screen choices, Bedside looks, theme. The page works from its own copy, sends changes 1.5 s later, and the last change wins. For number 0 that is off until it is switched on (meta `owner_keep`), because that sign-in is often shared at first.
5. At home, straight to the server (`home.py`, `home_routes.py`, `home.js`, `homecard.js`)
- The page stays at the outside address and reads from the home address when the right server answers there. It asks a question first (nonce and proof), so the pass never goes to a stranger. The pass is for GET on the list in `home.READS`, lives 12 hours at most, ends with the sign-in or a restart, and only counts without proxy headers and at a home address.
- An https page may only do this with `targetAddressSpace: "local"` (Chrome 142 and later), and Chrome asks the person once. That is why it is switched on for each phone. The address also goes into the page's `connect-src`.
- The older bar with the home address (`localbar.js`) is only offered where this fails.
6. Live video at home (`camstream.py`, `stream.js`, `camlive.js`; meta `cam_live`, off by default)
- ffmpeg copies the camera's H.264 into small MP4 pieces; the page plays them through `MediaSource`. Two viewers, 30 minutes per connection, and only for requests that come straight (`home.direct`), so never through a tunnel or proxy. Every viewer and listener is a connection of its own to the camera (marked `shortcut:`).
- The still pictures go on underneath. When the video has not moved for 4 s, or lags more than 5 s, they take over, and it is tried again after 3, 10, 30 and then every 60 s. H.265 is not played.
- The floating window still uses pictures.
7. Position check: models (`cammodels.py`, `cammodels.js`)
- The list (`CATALOG`, `CATALOG_DATE`) is written by hand: names and sizes from ollama.com, nothing measured. Switching the check on uses the chosen model, or else one that is there. "Compare on this picture" asks each installed model about the same picture.
- Fixed on the way: on touch screens the switches in Settings, Camera (`.tg`) were stretched into squares by the rule that makes buttons 44 px tall, since 0.31.0.
8. The camera teaches the sock's codes (`camposes.learned`, replaces `camposes.compare`; `camteach.js`)
- For each foot it counts which code the sock showed within 2 minutes of a picture, lying still. A name is offered after 20 checks from 2 nights with 80 % the same, and 3 answers to "Is this right?" for that word with 80 % right; or after 3 answers of your own that are all the same. These limits are first guesses. Nothing is named until "Use this" is pressed.
- Names per foot are in meta `bp_labels_left` and `bp_labels_right`; `bp_labels` (both feet, Settings, Device) counts where a foot has no name of its own. Live and Night then say the position "going by the sock". Diagnostics: `labels_by_foot`, `learned_from_camera`.
- Which foot it is goes by the date unless it is noted, so a wrong foot mixes up two sets of codes.
9. Room temperature from a Nest thermostat (`nest.py`, `nest_routes.py`, `nestcard.js`, `room.py`, table `room_temps`; guide `docs/nest-thermostat.md`)
- Off until someone enters three codes of their own Google project. Asked every 5 minutes, up to an hour apart after failures. Google's permission is in `nest.json` (0600) in the config folder, never in the database, a backup, the log or a report; a damaged file is not replaced.
- It is the temperature at the thermostat, which can hang in another room, and the screens always say so. The order for a night: typed by hand, then measured, then the usual range.

Installed copies
- The database gets new tables only, and nobody is signed out. The graph and the full screen change for everyone; own sign-ins, the short way at home, live video and Nest do nothing until someone sets them up, and no code gets a name before "Use this". The old choices on each phone are kept; someone who had "Fill the screen" starts with a picture that fills it. A bar with the home address stays until the short way works on that phone.
- A position check that was on with a model that is not installed stays on. The card in Settings, Camera says at once that it cannot work and offers the list.
- Tried on a made-up database, in turns: 0.40.1, 0.41.0, 0.40.1, 0.41.0. Sign-ins, code names, notes and the room temperature stayed.
- Going back to 0.40.1 works, but it knows only one account: someone who was signed in with a name of their own then counts as that account until the sign-in ends, and cannot sign in with that name.

Noticed, not changed: the section bar in Settings does not scroll to the chosen section; "Graphics memory seen" in AI setup is what the largest loaded model uses, not the size of the card, so "too big" can be wrong. Google also sends the humidity; it is not kept.

## 0.40.1: a stretch of sleep ends when the sleep reading stops
- `stretches.of` cut only at wakings (awake for 3+ minutes), so sleep before and after a hole in the readings, or a time without a sleep state (sock off, charging, out of reach), was added together: 3 h, then 35 minutes without a state, then 2 h 15 m gave "Longest stretch 5 h 15 m". It was like that since 0.21.0. A part now also ends after more than `stats.MAX_GAP` (5 minutes) without an asleep reading; shorter hiccups still do not cut. The parts still add up to Time asleep.
- New in the summary: `longest` ([start, end], shown on the tile) and `breaks` (parts that ended without a waking, shown under Wakings). A night saved on a phone by an older version has neither, and the tiles cope.
- `rhythm.summary` ("Longest unbroken sleep is usually") uses the same rule; it counted runs of readings without any waking blip before, so that number can get longer.
- Installed copies: nothing stored changes. Past nights are worked out again, so longest and average stretches of some nights get shorter (and their number of stretches higher). A share link holds a copy of the figures from when it was made, so older links keep the old numbers.
- Not proven: that this explains any particular real night. When the sock itself reports light sleep during a feeding, only a Feeding mark can correct it, and marks can be back-dated by 10 minutes at most (adding one to a past night is not built).

## 0.40.0: crying detection measured, limit 30 (`camcry.LIMIT`, was 50)
Method: 200 five-second clips from the public ESC-50 collection (40 of crying babies from 18 original recordings, 160 of 16 other home sounds, 10 each) and one talking sample (`jfk.flac` from the Whisper tests). Each clip was set to a chosen loudness, given microphone noise, sent through G.711 at 8 kHz and back to 16 kHz with the same ffmpeg steps the app uses, then scored in 3-second listens one second apart (609 listens at each of four loudnesses: 120 with crying, 489 without). Not a real room, a real camera or a real speaker.
- Per listen, crying caught / other sounds wrongly flagged. Limit 30: close by 95 / 5.1 %, normal 92 / 3.7 %, far 73 / 2.9 %, very far 42 / 0.6 %. Limit 50: 92 / 3.3, 85 / 2.0, 65 / 0.4, 25 / 0.0 (so 50 missed more crying and saved few false alarms). Over a minute of crying (4 listens): chance of a red dot at limit 30 close / normal / far / very far 100 / 99 / 98 / 68 %; of a phone message (two listens in a row) 95 / 92 / 82 / 42 % (limit 50: 95 / 88 / 72 / 19 %).
- Set off by (normal, limit 30): cat 23 %, creaking door 13 %, laughing 10 %, sneezing 7 %, rooster 7 %. Talking, a siren, coughing, a vacuum, a washing machine, snoring and water 0 %. NightOwl's own nursery sounds alone never scored above 5.3 %.
- Loudness (the "loudest moment" the test button shows): crying peaking at -48 to -42 dB was caught 9 % of the time, -42 to -36 52 %, -36 to -30 80 %, -30 to -24 88 %, -18 to 0 95 to 99 %. Sound at the very maximum (clipped) did worse, but that was only 7 listens. Hence `camcry.QUIET_DB = -36` and the hint under the test button.
- A nursery sound mixed in hides crying (crying at -30 dB; the sound 20 / 10 / 0 dB below it and 6 dB above; limit 30; no sound: 92 %): pink 86 / 65 / 9 / 2 %, white 78 / 53 / 5 / 0, rain 76 / 43 / 2 / 0, fan 88 / 62 / 15 / 1, brown 89 / 72 / 37 / 11, ocean 87 / 72 / 31 / 19, heartbeat 92 / 88 / 73 / 59. This is the nursery sound feature working against the camera's microphone: worth telling a user to keep the speaker away from the camera.
- Tried and not adopted: turning quiet listens up before scoring (no gain: 89 % caught at normal loudness against 92 %, with more false alarms); ruling out listens where the model's cat or laughing classes score above crying (82 % caught and 1.6 % false at normal loudness: ten points of crying lost for two points of false alarms, and missing crying is the worse mistake).
- Not built: lights that adapt to the room. A quick comparison on made-up room sounds: with a nursery sound playing, today's fixed levels (`meterlogic.STEPS`) show 2.7 to 3 lights all the time and crying adds 0 to 1 more; levels relative to the room's quietest tenth over the last minutes show 1 light for the room and 1.7 to 2.8 for crying nearby, but only 1 for crying far away or under a loud nursery sound (fixed levels: 3.0 to 3.1). In a quiet room they did clearly better, also because they held the loudest half second of the last 3 seconds: 5.0 / 4.8 / 3.0 lights on average for crying close / at normal loudness / far away, against 3.4 / 2.3 / 1.1 today. Nothing was tried with a real room or a real camera. A try at subtracting a steady background sound before scoring was prepared but never scored.
- Data: ESC-50 is licensed CC BY-NC 3.0 (its ESC-10 subset CC BY). The files were used only on the dev computer, are not in the repo or the image, and were deleted afterward; keep it that way. The scripts lived in a temporary folder that was cleared, so they are gone: the method above is enough to repeat it.
- Installed copies: a limit saved in Settings is unchanged; copies that never saved one go from 50 to 30, so they may note and message more crying (still two listens in a row, at most one message every 10 minutes).
- Help text in Settings: `fold()` shows a card's first small paragraph as one sentence plus "More", but only when that sentence is under 130 characters, so start with a short one. A warning (`warn-text`) is skipped and always shows whole.

## 0.39.1 fixes (a full read-through; each one was reproduced on 0.39.0 first unless it says otherwise)
Camera, server side
- Pictures come first. `camwatch.Watcher` (loop, pictures, pausing) and `camnotice.Noticing` (movement, sound, position, webhook) are split. Listening, the AI, the camera's events and notifications run beside the loop (`Watcher.aside`, one of each kind at a time); before, each 3-second listen held the picture up. The camera's events get at most 2 s (`ONVIF_WAIT`) before the last known answer is used.
- `camera.sound_input` asks for the sound only (`-allowed_media_types audio`). Before, every listen and the meter made the camera send its whole video. A camera that refuses is asked for everything (`listen`, `sound_stream`). Measured with a pretend camera sending 3 Mbit/s: 1.2 MB of video for a 3-second listen before, none now.
- `Watcher.error` is only about the picture, and the page gets it only when there has been no picture for 30 s. Problems with an extra go to `Watcher.trouble` (sent as `trouble`): they used to replace the picture with "Camera needs attention".
- Pausing, removing the camera or switching the meter off stops everything at once (`awake`, `forget`, `Meter.stop`). ffmpeg never outlives a request nobody waits for (`camera.stop`). A camera that did not answer gets 5 s of rest. An outage of 30 s or more leaves one line in the log.
- `camevents.latest`: a note older than 12 hours is no longer sent as the latest (the screens show a time without a date). New index `cam_events_ts`.
- Smaller: the first comparison after a long gap or a new area is not movement; the webhook needs the same answer twice also right after a start; whole words only for the position; 0 dB was shown as -99; the AI server from the environment settings also counts for the camera.
Screens
- `metercard.js`: the crying face showed all the time, because an SVG element has no `hidden` property. The attribute is used now.
- `camstate.js` (`pictureState`, `vitals`, `camNotes`) and `hero.js` (`heroState`, `alertText`, `aged`) hold what the screens say, without page access. A picture older than 20 s says "Not live" and is dimmed; the sock's numbers in Full screen and the floating window keep aging, and say "Can't reach NightOwl". Before, both could stay frozen and look live.
- `camcard.js` rebuilds only when the kind of screen changes. New notes used to rebuild it, which also stopped Listen. It also stayed on "not available" if the server was away when the page opened.
- `camsound.js`: one player for the page, restarts by itself, and beeps with a bar on screen when it cannot. On the server a phone that takes no sound for 15 s (`cam_routes.SEND_S`) loses its place; one that dropped off the network used to keep one of the two for many minutes.
- `campip.js` follows the Full screen choices (it ignored most of them) and is driven by a worker (`ticker.js`), because a page in the background has its own timers slowed. `meterlogic.js`: one light is "quiet", none is "no sound", with the reason in words.
Elsewhere
- Shared nights and months did not open for signed-out visitors since 0.23.0: `nightchart.js` had started to import private scripts. `markText` moved to `format.js`; a test walks the imports of `share.js`.
- Notifications: `Urgency: high` for the urgent kinds (`nudges.URGENT`, now with `cry`), a tag per kind and `renotify`, all phones at once, and a crying message is dropped after 10 minutes if it could not be delivered. Not tried on a phone.
- Month in review, What changed, the rhythm and the comparison now count a feeding noted by hand as awake, like Night and Trends (`stats.night_rows`).
- Night has the figures that 0.21.0 and 0.24.0 had only put on a shared night (`nightTiles`). A tap on the night chart also reads the dots.
- A theme chosen on the device keeps the release in its address (`theme.js`, `bedside.js`), so it is part of the offline copy and never an old file.
- Stopping takes about half a second while someone listens (it could wait a minute). A long AI answer is read whole.
- Wording: no he/him/his in the app and the README; places are named as they are now (Settings, with its sections).
How it is tested: `tests/fake_rtsp.py` is a pretend camera for the real ffmpeg; `tests/fake_page.mjs` is a pretend page for the real scripts (`ui_behavior.mjs`). Both are new.
Checked by eye in a browser at phone size with the pretend camera: Live, Full screen, an outage of the camera and of NightOwl, listening for a minute, both themes, every Settings section, a shared night signed out. The floating window was checked up to the last step (this browser cannot float one).

## After 0.29.0 (docs only, no release, no version change)
- `docs/local-access-split-dns.md`: how to make one web address go straight to the NAS at home and through Cloudflare away from home (router DNS record plus a reverse proxy with a certificate), and the VPN alternative. Written from general knowledge, not tried on a real network; menu names are pointers only. Auto-switching to a secure local name inside NightOwl is not built; 0.41.0 takes the short way at home without a second name.

## 0.39.0 adds
- Live sound meter and crying face, off by default (`cam_meter`; `camaudio.py`, `meterlogic.js`, `metercard.js`, `meter.css`, theme names `--meter-low/-mid/-high`). Phones poll `GET /api/camera/level` once a second (only while the page is visible); the request keeps one ffmpeg audio connection (`camaudio.Meter`, 16 kHz s16le, 1 s chunks) open for 20 s after the last ask. It gives the dB level (lights by `meterlogic.LIMITS`, a first guess), loud-sound notes, and every 3 s a crying score (`camcry.check`, so notes and notifications behave as in 0.37.0). While it runs the separate 20/60 s listens are skipped. After a failure it waits 15 s before reconnecting (so a camera without sound is not hit every second). The face shows for 30 s after a score at or above the crying limit. Shown on the Live card, Full screen (item `meter`) and the floating window (drawn on the canvas).
- NOT verified: anything with real camera sound. The browser check used a fake camera with no RTSP (the route returned its plain error) and a stubbed `/api/camera/level` to move the lights and show the face. Unknown: the camera's own load with a steady listen (it choked earlier on a heavier stream), whether the light limits suit a real room, CPU on the NAS for a second-by-second level plus scoring every 3 s, and the floating window on a phone (unchanged risk from 0.38.0).

## 0.38.0 adds
- Float over apps (`campip.js`, `pipdraw.js`, button in `camcard.js`): picture-in-picture for a phone. Browsers only float a `<video>`, so the picture and vitals are drawn on a hidden 640x360 canvas every second (`pipdraw.paint`), `captureStream(5)` feeds a muted video, and `requestPictureInPicture()` floats it. The picture is re-fetched every 5 s and status every 15 s; it uses the saved zoom and the Full screen item choices. Red frame for two minutes after a `cry` note. The button is hidden when `document.pictureInPictureEnabled`, `captureStream` or `requestPictureInPicture` is missing. Drawing is tested by `tests/pip_logic.mjs` (fake canvas, run from `test_extras.py`).
- NOT verified: the floating window itself. The browser pane has no picture-in-picture (the button correctly stayed hidden), so nothing was floated; only the canvas drawing was checked. Unknown on a real phone: whether Android Chrome keeps updating the canvas while the page is in the background (timers may be slowed or frozen), whether iPhone Safari accepts a canvas stream in picture-in-picture, and whether the window can be resized. No sound in the window; crying is meant to come through the 0.37.0 notification. A real-video version of the window is not built (0.41.0 has live video on the page at home).

## 0.37.1 adds
- Live camera card (`camview.js`): the picture frame was `touch-action:none`, so on a phone a scroll that started on the picture never reached the page. On touch screens (`pointer: coarse`) it is now `pan-y` and dragging the zoomed picture needs the Move picture button (`none` while on); mouse use is unchanged. Checked only with the browser pane's phone emulation, not by finger on a real phone.

## 0.37.0 adds
- Crying detection, off by default (`cry.py`, `camcry.py`, `camera.listen/peak_db`, `camcry.js`, `models/`). YAMNet (Apache-2.0, float16 ONNX, 7.5 MB, in the repo with `models/NOTICE.md`; its SHA-256 is checked at load and by a test) scores the 3-second listen: log-mel features are computed in numpy as YAMNet's `features.py` does (checked only by sanity: silence scores Silence, a tone Beep, noise White noise), crying score = max of classes 19 and 20 over the clip. With it on, listening runs every 20 s (60 s otherwise) from one recording that also gives the loud-sound dB. Settings: `cam_cry`, `cam_cry_push`, `cam_cry_thr` (10-95, default 50). Dot kind `cry` on the night chart (`camevents.KINDS`); notification = two listens in a row at or above the limit, at most one per 10 minutes, through `Nudger.notify` (bell and phones; set on the watcher in `__main__`). Test button: `POST /api/camera/crytest`.
- New dependencies: `onnxruntime` and `numpy` (pinned in `requirements.txt`); `cry.available()` is false without them and the card says so. The Docker image grows by their size; the image was NOT built here (no docker on the dev computer), so the first CI/publish build is the first real build with them.
- NOT proven: any accuracy on real crying (the 50 % limit was a guess, measured in 0.40.0; YAMNet scores are not probabilities), the camera's real audio format and sample rate (ffmpeg resamples to 16 kHz), CPU use on the NAS (one thread per scoring, about every 20 s), memory use of the loaded model. Needs real clips of crying and of quiet to tune.

## 0.36.1 adds (the full screen was rebuilt in 0.41.0)
- Full screen 'whole picture' mode: the image now sits in a centered 16:9 box (`.cf-box`) and the saved zoom is applied inside it; in 0.36.0 the zoom origin was the whole screen, so the picture sat at the top. Assumes the camera picture is 16:9. Checked only in a phone-sized browser view with a test picture.

## 0.36.0 adds
- Offline copy logic is covered by `tests/sw_behavior.mjs` (Node, fake cache and network; run from `test_extras.py` when `node` exists). The built-in browser pane refused to register any service worker (even a plain script), so the real worker has NOT been run in a browser.
- Offline copy (`static/sw.js` + `offline.js` + `offlinecard.js`): the worker (served with the release number put in, `web.py service_worker`) caches `/` (only when the page names this release's files) and the files under `/static/v/<version>/` and `/themes/v/<version>/`; it never touches `/api` or anything else. The page is network-first (6 s), and a 5xx (a Cloudflare error page), a timeout or a network failure serves the saved page; the app then paints its own saved readings (`live.js paintSaved`). Registered at start (`app.js startOffline`; the push card registers the same worker). The off switch is the device's `nightowl-offline` localStorage value plus a flag in a cache (`nightowl-off`) that the worker reads, so it holds while offline; turning it off deletes the copies. `?nosw` on the address skips the worker. Old release caches are deleted only after the new one holds a page. Needs https or localhost and one online visit.
- Full screen correction (made in this release): 0.35.0 made 'fill the screen' (cover) the default, but on a tall phone that crops away about three quarters of the picture and the saved zoom then magnified it again, so it looked like a blurry patch. The default is now the whole picture (contain, with the saved zoom); 'Fill the screen' is an opt-in switch that crops without the zoom. A tall phone held upright still has black above and below; turning the picture sideways to fill it is not built.
- Untested: real Cloudflare error pages (only a stopped local server was tried), iOS Safari and Android over https, and a Cloudflare Access login in front of the app (its redirect cannot be saved).

## 0.35.0 adds (the full screen was rebuilt in 0.41.0)
- Picture check (`POST /api/camera/picturecheck`, `camlook.describe`, `static/campicturecheck.js`): sends one current picture to the chosen local AI server (local addresses only, as for the position check) with short questions and returns the answers plus the model and seconds. Nothing is saved or noted. The extra switch `cam_look_more` (default off) adds face covered / blanket / other things; it only affects this test. All answers are guesses; accuracy on real nursery pictures, and at night, is unmeasured.
- Full screen (`camfull.js`, `camfull.css`): picture fills the screen by default (`object-fit: cover`, position from the saved zoom); 'Show the whole picture' (`fit` in `nightowl-fullscreen`) uses contain. Stats are a top bar and a bottom bar; no reading shows 'text + Last reading X ago' instead of dashes; only `heroState` classes other than 'note' and active alerts make the red bar, and an alert is not repeated as text. Unverified on real phones; the cover crop with a saved zoom is unchecked.

## 0.34.0 adds
- Setting `cam_gap` (seconds, one of 5/15/30/60/120, default 60): the least time between two movement notes, for both the camera's own events and picture comparison (`camsense.gap`, `Watcher._note(gap=)`). Sound and position notes keep 60. Shorter gaps mean more rows in `cam_events` (pruned as before) and more dots on the night chart; whether the chart stays readable at 5 s is unchecked.

## 0.33.1 adds
- Trends bar charts (`charts.js` `barChart`, new `name` argument): a tap shows a note with the date label and figure, and an 'Open this night' link when `onPick` is given; before, a tap jumped straight to the night. The note is hidden by `readout.js` on a tap elsewhere. Also applies to the signal dropouts chart (figure only). The Schedule card still opens the night on tap (not changed). Not tried on a phone.

## 0.33.0 adds
- Movement from pictures (`camsense.py`): the tiny picture is 64x36 gray pixels (was 32x18); movement = average change OR share of pixels changed by more than 15, against a limit chosen by sensitivity 1-5 (`LEVELS`, default 3). All numbers are first guesses; nothing was tested on a real nursery. Default 3 is more sensitive than 0.32.0 because of the share measure.
- Settings, Camera, Movement and sound: sensitivity select, 'count only the part I have zoomed in on' (saves the device's zoom as `cam_area` = 'zoom,x,y'; the server crops with ffmpeg, validated numerically first), and a Movement test (`/api/camera/motiontest`, `static/camtest.js`): bars of the last 40 comparisons with the limit line. While it is open the watcher checks pictures every 2 s for 30 s after each poll, even with the camera's own events on (those still decide the notes; the test only compares pictures on the side).
- New saved settings `cam_sens`, `cam_area`; older copies fall back to defaults. Unverified on the real camera and nursery.

## 0.32.0 adds
- Live page: `#cam-card` moved above Right now; `#h-cam` under the status line shows the latest camera note (camcard.js `topLine`); `#refresh` button in the hero; marks card has three big quick marks (QUICK in markscard.js) and the rest behind "More marks"; `#hr-range` bar (live.js `rangeBar`, hidden while awake or without a usual-range band); "Tonight and last night" compare card (live.js `compare`, tonight from `night.summary`, last night from `status.last_night`); bigger numbers; the skin chart is in a `<details>` and is drawn only when opened (a chart drawn while folded has no width).
- Full screen camera (`static/camfull.js`, `camfullprefs.js`, `camfull.css`): fixed overlay with the picture (same saved zoom as Live), see-through stats, tap for Listen / Stats on-off / Exit, keeps the screen on (wake lock) and tries the browser's fullscreen (iPhones refuse; the page still covers the screen). What shows is chosen in Settings, Camera, Full screen view; stored in localStorage `nightowl-fullscreen` per device, not on the server. Sound moved to `camsound.js`.
- Unverified on a phone, on iOS, and with the real camera. Reported from use: movement detection is poor; see "Movement" notes in the next release plan (not built).

## 0.31.0 adds
- Settings has a Camera tab (`static/camsettings.js`, cards via `fold`; setup flow in `static/camsetup.js`): camera on/off state and pause, smaller stream, movement and sound, position check (with the sock comparison), pause on charger, webhook, and a Danger zone with Remove camera. The tab's dot is green when the camera is on and has no error, red on an error, none when off. The Live card (`static/camcard.js`) is now only the picture, zoom, Listen, Pause, the latest-notes line and a Camera settings link; it shows 'needs attention' with the error, 'Paused', or 'Set up a camera'. Opening Settings from Live sets `nightowl-settings-section` to Camera. No server or saved-setting changes, so installed copies just get the new screens.
- A camera with a problem retries from the Live card every 5 s (the picture request is what makes the server look again), so a fixed camera clears its own message. Unverified on a phone and against the real camera.

## 0.30.0 adds
- Live page: the alerts card moved directly under the status line; `#live.stale` dims the Right now / Skin / Sleep / Battery numbers when the last reading is over 180 s old (same limit as the hero's fresh check); `live.js` `paint()` keeps `latest_age` counting every 10 s without a network call; the page refreshes on `visibilitychange`.
- Camera watcher takes pictures only while a page is looking (`Watcher.for_viewer`, `watch_until` = last request + 20 s), or when movement by pictures (no ONVIF events) or the due position check needs one; the picture route takes one on demand. Sound listening and ONVIF events run as before. The card stops fetching pictures while it is scrolled out of view (IntersectionObserver). Effect on the camera's load is unmeasured.

## 0.29.0 adds
- Smaller stream switch: meta `cam_rtsp_small` (the camera's other ONVIF stream path, same port as the main one) and `cam_stream` (`small` or `main`/empty). `camera.stream_path` picks the path for every ffmpeg stream call (picture, sound, Listen). Off by default. Cameras set up before this get their second stream by asking ONVIF when the switch is first turned on. The pictures taken from the camera's web page, if that is what the camera uses, are not affected. Not tried on the real camera: whether `/ch1` plays, and how much lighter it is, are unmeasured.

## 0.28.3 adds
- `POST /api/camera/connect` now saves the camera with `cam_on = 1` when a picture comes back; the card no longer has the "Is this your camera?" step (`confirm` route kept for pages opened before the update). Seen with the real Thingino (Raptor) camera: main stream `/ch0` is 1080p H.264 30 fps with G.711 mu-law 8 kHz mono sound, ONVIF lists `/ch0` and `/ch1`. NightOwl pulls a full session each time it takes a picture, which is heavy for that camera; preferring the smaller stream or keeping one stream open is NOT done.

## 0.28.2 adds
- `camonvif.stream_addresses` (GetServices, GetProfiles, GetStreamUri; only path and port of the reply are used, never its host) feeds `camera.probe`, which tries those first, then the guessed paths on port 554; the first address is tried over TCP then UDP. New meta `cam_rtsp_port`, `cam_rtsp_transport`, used by every ffmpeg stream call. Not run with a real login: against the real Thingino camera with a made-up login the web page and ONVIF refuse it (as expected) and every stream address drops the connection at once, by TCP and UDP, even for a bare unauthenticated OPTIONS request from another computer. Why the camera does that is not known.

## 0.28.1 adds
- `camera.rtsp_snapshot` now raises `RuntimeError` with a plain reason (`camera.plain` maps ffmpeg's complaint); `probe` lists what each try returned in its error text, and gives the first stream try 20 s (later ones 10 s; the running watcher uses 15 s). Reason: a Thingino camera that works in Protect would not connect and the only message was generic. The stream step has still never been run against a real camera stream with the real ffmpeg in the image.

## 0.28.0 adds
- `camonvif.py`: ONVIF pull-point events (GetServices, CreatePullPointSubscription, PullMessages) with a WS-Security password-digest login (the stream login). Only the configured host is contacted (addresses in replies are reduced to their path). `camwatch._onvif` pulls every 5 s, notes `motion` with value `camera`, renews the 1-hour subscription at 50 minutes, retries 60 s after a failure, and the picture comparison runs whenever events are not working. Setting `cam_onvif` (default on). Written from the ONVIF standard and checked only against a fake camera; NOT tried on the real Thingino camera. Unknowns: whether it wants the digest in the SOAP header or an HTTP digest, its clock (the digest includes the time), and its topic names (anything with `motion` and a true value counts). Only motion is used; person/vehicle topics are ignored.

## After 0.27.1 (docs only, no release, no version change)

Not tried with NightOwl: read from one camera, nothing here is wired in.
- `docs/camera-signals.md` lists what a Thingino camera (Raptor streamer, on-camera detection) can report and what NightOwl could use it for: the camera's own motion event, person/vehicle events, exposure numbers as a stand-in for room brightness, Wi-Fi signal and health, plus camera-to-NightOwl alerts by webhook or MQTT.
- Facts worth keeping from that camera: ONVIF and the video stream share one login and accept **digest only** (no plain Basic); the picture page `/x/ch0.jpg` wants the camera's separate web login; a firmware flash resets the stream login to the project default.
- Not verified: any event reaching NightOwl, whether the detector sees a sleeping baby, night and infrared brightness values, and the ONVIF imaging calls.

## 0.27.1 adds
- `camera.probe` no longer gives up at the first refused web login: it carries on through the other picture paths and the stream paths, and only reports a wrong password if nothing worked. Reason: a Thingino camera was reported to work in Protect but NightOwl said wrong login. Cause is a guess (different web and stream logins); not tried on the real camera.

## 0.27.0 adds
- Camera picture zoom/pan on the page (`static/camview.js`, localStorage `nightowl-cam-view`). Live sound: `GET /api/camera/sound` runs ffmpeg on the RTSP stream to mono 48 kbps MP3 (`camera.sound_args`), 30 min and 2 listeners at most, stops while paused. Local-address bar (`static/localbar.js`, localStorage `nightowl-local`, Settings > Access; since 0.41.0 only offered where the short way at home does not work). Not tried with a real camera stream with audio, on a phone, through Cloudflare, or at home on a real network; the bar cannot probe the local address from an https page (mixed content), so it only offers it. The AI position check still gets the whole picture, not the zoomed crop.

## 0.26.0 adds
- Camera AI check now returns one word (`camlook.pose`: back, stomach, side, empty, or `moving` when a movement note is under 60 s old, or `unclear`), stored as `cam_events` kind `pose` (older `look` rows just age out). `camposes.compare` (since 0.41.0 `camposes.learned`) pairs each pose with the nearest sock `bp` within 2 minutes (off the charger) for the card. Optional webhook (`camhook.py`, meta `cam_hook`, `cam_hook_key`, local addresses only, 2 checks in a row, retried while it fails). Not tried with a real camera, model or UniFi; the model's accuracy is unmeasured.

## 0.25.0 adds

Checked only with a fake local camera.
- Camera pause: `cam_paused` (by hand) and `cam_charger_pause` (off by default). While paused nothing is fetched, noted or shown. "On the charger" means the newest stored reading is charging and not older than 12 hours (`camwatch.docked`); if polling is paused for charging, the camera resumes only when readings resume.

## 0.24.1 adds

Guess-based fix: the cause of music starting on the charger was never confirmed (start mode and time unknown).
- `soundrules.foot_begun`: the "on_foot" start needs 3 readings in a row with hr 50 to 230 and a known sleep state, and nothing within 15 minutes of a charging reading. Also fixed in `sound.py`: if NightOwl started with no sock on, the next session was ignored once (now `foot_done` is 0 for "none yet").

## 0.24.0 adds

Not tried with a real camera, ffmpeg or a vision model: only a fake local camera in tests and a browser check.
- Camera (`camera.py`, `camdiscover.py`, `camwatch.py`, `camlook.py`, `camevents.py`, `cam_routes.py`, `static/camcard.js`): ONVIF discovery (UDP multicast, needs host networking), probe of usual HTTP snapshot paths and RTSP paths, picture every 5 s, motion by comparing 32x18 grey pictures (ffmpeg), loud sound by a 3 s volumedetect every 60 s, optional AI description every 120 s through the Ollama server chosen on the AI card. Limits in `camwatch.py` are guesses. Events live in `cam_events` (30 days), shown as dots on the night chart.
- Settings keys `cam_*` in the meta table; the password is stored there and never returned by the API.
- Dockerfile installs ffmpeg; the compose example now uses `network_mode: host`.
- New averages from `stretches.of` (wakings, awake minutes) and `stats.summarize` (`sleep_hr`) on Night tiles and Trends tiles.

## 0.23.0 adds

Not tried on a real sock. Changes come from one real test (only 3 or 4 readings per step, code 1 in nearly every step).
- Position test (`positiontest.py`): settle 45 s (was 15), readings with movement over 10 are ignored, a step is "clear" with at least 4 calm readings (a 3 minute step gives about 4, a 4 minute step about 6, because the sock reports about every 30 s) and a 60% share (was 2 and 70%), steps are now 8 (left and right side repeated), test limit 60 minutes, `repeats` in the result compares a position with its repeat. The screen offers 2, 3 and 4 minute holds only; the server still accepts 60 and 90.

## 0.22.0 adds

Not seen with real data.
- Marks gain `feeding`, `fed` and `foot` (left/right). `feeding.py`: readings from a feeding mark until done feeding, the next asleep/woke mark, or 40 minutes show as awake (applied in `stats.night`, `stats.trends`, `liveinfo.compute`/`last_night`, and the Live latest state; stored readings are not changed).
- `insights.foot_of(db, night, tz)`: newest foot tap in that night (noon to noon) wins, then the night note tag, then the odd/even date rule.

## 0.21.0 adds

Not checked against real nights; the 3-minute waking rule (`liveinfo.WAKING_S`) is a guess.
- `stretches.py`: asleep minutes in each stretch between bedtime and wake time, cut at each waking (same rule as Live; since 0.40.1 also at gaps). Gives count, average, longest. Added as `stretch` to night summary, trends rows and Live `last_night`; shown on Night tiles, a Trends chart and the Live Last night card.

## 0.20.0 adds

Not seen on a real phone or with real nights. Only checked with made-up data in a browser.
- Trends: the Bedtime and Wake time bar charts (bars from the bottom made no sense for a clock time) are replaced by a Sleep schedule card (`static/schedulecard.js`): median bedtime and wake time of the last 14 good nights (at least 60 minutes covered), the spread of each (standard deviation in minutes), and one dot per night on a strip of 90 minutes either side of the usual (dots past that sit at the edge). Needs 3 nights. The existing rhythm card text is unchanged.

## 0.19.0 adds

Not seen on a real phone. NOT known: whether the estimate is any better than the sock's state. Its numbers are untuned guesses and nothing has been scored against real marks yet.
- Live "Note what's happening" card (`static/markscard.js`, `mark_routes.py`, `marks.py`, table `marks`): Rocking, Asleep now, Woke up, and a body position (back, left side, right side, tummy, held), each "just now", 5 or 10 minutes ago, with Undo last. Marks change nothing by themselves. They show as dots on the night chart and in diagnostics (`marks`).
- NightOwl's own guess (`estimate.py`): moving is awake; asleep needs calm movement and a heart rate nearer the asleep level than the awake level (levels are weekly medians of the sock's own readings, needs 30 calm asleep readings); the sock's "awake" is overridden only after 5 calm, low-heart-rate readings in a row. It is shown on the Sleep tile only when it disagrees with the sock, and as a second strip under the sleep strip. It changes no totals, wakings, alerts, sound, events or MQTT. The existing stricter check in `settled.py` is separate and unchanged.
- Scoring (`scoring.py`, diagnostics `sleep_scores`): for each Asleep and Woke mark in the last 30 days, minutes until the sock and the guess agreed (null if not within an hour; 0 means it already said so), and for each position mark the sock position codes (`bp`) seen 1 to 4 minutes later. Read it with an access key after some days of marks.
- The night chart's cache now also watches `marks_rev` (changed on every mark). The estimate uses today's levels even for older nights.
- Next stages (not built): use the scores to tune or learn, then an optional setting (off by default) to use the guess as the main state.

## 0.18.0 adds

Not seen on a real phone. The pre-waking list has not been looked at with real nights yet.
- Night chart gets a fourth panel, Restlessness (the sock's `movement`), between oxygen and sleep. It only appears when the night has movement values. Also shown on shared nights, and the tap readout lists it.
- Diagnostics gain `pre_waking` (`prewake.py`): for up to 20 wakings in the last 14 days, the 30 minutes before each as `[seconds before, hr, movement, sleep code]` plus the hour before that (median hr, mean movement). A waking needs at least 10 asleep readings in its lead window. Purpose: look at real nights before building a "may be waking up" notice. That notice does not exist yet; if built it ships switched off and logs each notice and whether a waking followed within 15 minutes.
- `liveinfo.waking_spans` now holds the waking logic; `wakings` counts it (same result as before).
- Open idea, not built: reconcile the sock saying awake while the baby is being rocked asleep (a "rocked" note that is compared with the sock's state).

## 0.17.0 adds

Not seen on a real phone. Only checked with made-up data in a browser.
- Live page regrouped (Right now, Tonight so far, Last night): monitoring time and wakings moved under the Tonight chart, Last night is one card (asleep, wakings), a 30-minute heart-rate sparkline sits on the heart rate tile (`live.js`, `spark`).
- While awake the heart-rate note shows "the usual asleep range is X to Y" and no above/below verdict, since the stored range is for sleep only. No awake range exists yet.
- What's new: the version line at the bottom opens a list (`static/whatsnew.js`, `NEWS`); after an update a bar says "Updated to X" once per device (remembered in local storage; the first visit only records the version). Add an entry for every release: `tests/test_whatsnew.py` fails if the first entry is not the running version.
- Night chart (Live, Night and shared night pages) is three stacked panels on one time axis: heart rate with the usual asleep band, oxygen (axis 90 to 100, or 80 to 100 if it dipped under 90), and the sleep-state strip. It moved from `charts.js` to `static/nightchart.js` (public for the share page). Tap readout unchanged. Not checked on a real phone or with real nights.

## 0.16.2 adds

Not seen on a real phone. The "awake" wording fix was not seen working in a browser (the tap readout could not be triggered in the test); it is a one-line change.
- Night chart tap readout says "awake" instead of "awake sleep" (light and deep still say "light sleep" and "deep sleep").
- Trend charts (bar and line) grow their left margin to fit the widest axis label, so times like "6:28 PM" are no longer cut off.
- Known and unchanged: the Bedtime and Wake time charts scale to the data, so a few nights that differ by a couple of minutes look very uneven.

## 0.16.1 adds

NOT tried on a real phone: sound, vibration and keeping the screen awake depend on the phone and browser.
- Position test fix: the countdown was frozen. Each redraw reset its clock offset from the same old server time, so the timer never moved and never reached the next step. Two live runs on the first test day each got only step 1 (cause confirmed from the stored runs, not from the screen).
- New screen: Start begins step 1 at once, a big mm:ss countdown with a bar, "Step n of 6", then a beep, a buzz and "Change now: <position>" with a big Ready button that nudges every 15 s. Step lengths offered: 90 s, 2, 3 (default) and 4 minutes. 60 s is still accepted by the server but no longer offered.
- Measured earlier: signal tests at 30 s polling gave one new value about every 30 s (longest gap 46 s). Faster than 30 s was never tried; the settings floor is 30 s.

## 0.16.0 adds

NOT tried on a real sock or base station. It is not known that asking less often prevents the stall; this is a way to find out.
- Settings, Device, "While the sock is charging": keep checking (default, same behavior as before), check every 5 minutes, or stop until a set time. "Stop until" only applies between the two times (default 07:00 to 17:30), so a top-up at night never stops recording; outside them a charging sock is checked every 5 minutes. A sock put back on during the pause is not seen until the pause ends. A signal or position test overrides it.
- After a slowed-down wait the first answer from Owlet is old (the request is what wakes the base station), so the collector asks once more a minute later (`collector.py`).
- Tapping a night chart now says "sleep state not reported" instead of "unknown sleep" (the sock sends state 0; in the few live cases looked at, there was movement). Totals are unchanged: it counts as not asleep.
- A test with a fixed birth date failed as the calendar moved; it now derives the date.
- Stall log (`stalls.py`): when readings stay old for 10 minutes and 3 checks, the start, end, charging state and battery are kept (last 100), shown on the same card and in diagnostics as `stalls`. Paused time is not counted as a stall.

## 0.15.2 adds

NOT tried on a real phone. Found after 0.15.1: the public share page loaded its files from plain `/static/...` addresses, which Cloudflare caches for about 4 hours whatever the server says, so a phone that had opened a share link recently kept the old page and saw no change. The share page now loads files from `/static/v/<version>/...` like the main pages, and the sign-in guard treats those addresses as public exactly when the plain address is (`auth._unversioned`). Links need no change. The page itself is never cached, so it points at the new addresses at once, even on a phone that cached the old files.

## 0.15.1 adds

NOT tried: on a real phone or a real share link. Checked in the browser pane with made-up readings and by unit tests.
- A night share link now shows the same tiles as the Night page (time asleep, heart rate, oxygen, skin temperature, readings), the Restlessness chart and the Skin temperature chart, under the existing heart rate and oxygen chart. Code: `static/nightcards.js`, used by `static/share.js`. The Night page in `app.js` still has its own copy of these tiles and charts (small duplicate, not merged).
- The saved copy of a night now carries `skin_unit` (a viewer is not signed in, so the page cannot ask) and `bp_labels`. The position code (`bp`) goes into the copy, and the Body position strip is drawn, only when the user has labeled codes; otherwise neither is sent. Links made before 0.15.1 have no unit (page falls back to the default, Celsius) and no extra data, but still show the new tiles and charts.

## 0.15.0 adds

NOT tried: on a real sock, a real baby, or the real server. The test card was clicked through in the browser pane with made-up readings, and the analysis only by unit tests.
- Read-only diagnostics (access key) gained: `body_position.recent_codes` (last 90 minutes as [unix time, bp code, movement, sleep flag], no vitals), `body_position.by_code_and_foot` (the code profile split into left and right foot nights), `field_activity` (last 12 hours: how often each raw sock field changes between readings, sample values, how long it holds, and the typical gap between readings) and `position_tests` (last 3 test runs analyzed).
- Foot rule (`insights.foot_of`): a "left foot" / "right foot" tag on the Night note wins; otherwise the morning date decides, odd = left, even = right. The morning date, not the evening one, because the user reported the left foot on the evening of Dec 14 (even) and that night ends on the odd Dec 15. This is an inference from one night; check it.
- Position test (Device page, `positiontest.py`, `postest_routes.py`, `static/postestcard.js`): six steps (back, left side, right side, stomach held awake, held at 45 degrees on a chest, back again), each started by a Ready tap and held 60/90/120 s; fast polling (30 s, the lowest the settings allow) for up to 40 minutes or until Finish. Per step it shows the codes seen after the first 15 s, whether one code is clear (at least 2 readings and 70 percent), how many seconds after the tap the code first changed, and how many seconds each other raw field took to change. It labels nothing. The sock may report no faster than about every 30 s, so a step has only 3 to 4 readings; that was not measured at fast polling on this sock beyond one earlier signal test.
- Night note tags gained "left foot" and "right foot".

## 0.14.1 fixes

NOT tried: a real restart on the NAS, a real phone, or full screen on a real phone (the browser pane does not allow it).
- A restart hole no longer resets "Asleep · N min", the level minutes, monitoring time, the sound's "asleep for N minutes" wait, the Asleep event and the MQTT sensor. `restarts.fill` copies the reading before a hole of 2 to 30 minutes when a NightOwl start was recorded inside it and both sides match (same sleep state, sock worn, off the charger). The filled readings are marked synthetic, live only in memory, and are not in the Night totals (those still count only observed time). The Night page still lists the gap. A hole with no recorded start, a different state on each side, or over 30 minutes still breaks the run. It cannot know about a waking inside the hole.
- Bedside: Full screen (a setting, on by default) asks the browser to hide its bars when the bedside screen opens and again on a tap. Needs a phone that allows it; not available on iPhones. The phone's own system bars and any always-on display are not under NightOwl's control.
- Bedside settings rebuilt: a live preview at the top (real numbers when there are any, sample numbers otherwise), one card per item (switch, S/M/L, arrows), a Text size slider (70 to 140%), a note listing burn-in risks (drift off, brightness over 80%, a large undimmed clock), 24-hour clock, Show AM/PM, Dim the clock (on by default), "Color the sleep level by state" (on by default; new theme names `--state-deep/-light/-awake` in all six themes), and "In the quiet screen, show the clock too". Level changes now fade over 2.5 s. All saved per device in the same localStorage key; old copies fall back to defaults for the new fields. Skin turns the warning color at 3 °F above usual (same number as SKIN_ALERT_F in liveinfo.py; a copy, so change both). Checked in the browser pane only; not on a real phone, and the colors were not looked at on an OLED in a dark room.
- Bedside brightness: the slider seemed to do nothing for two reasons. The settings panel covered the screen, so the change was invisible until Done; and any alert (even "Setup needed" or the sock on the charger) forced the whole screen to full brightness. Now the panel turns see-through while the slider is held, and an alert is its own line (full brightness for 2 minutes, then at least 70%) while the screen keeps the chosen brightness and dimming. The alert line drifts with the rest. Checked in the browser pane only; the real effect on an OLED panel is not checked.
- The sign-in page said restarting the app ends a sign-in; that has not been true since 0.11.0. Fixed.

## 0.14.0 adds

NOT tried: a real OLED phone, a Z Flip cover screen, the screen lock on a real phone, or a real night. Looked at in the browser pane with made-up data only.
- Bedside screen rebuilt (bedside.js, bedsideprefs.js, bedsideview.js, bedsideset.js; themes amberlight/greenlight/bluelight added next to redlight): black page, items with on/off, Small/Medium/Large and order, three saved looks (Night, Nap, Cover), color, brightness, auto-dim after 1 or 5 minutes, drift every 30 s, rotate (off, left, right, or long side always, done with CSS so it works with auto-rotate off), quiet mode (level only until a tap), a big bright alert line (the same text as the Live headline, or the sock's alert names), and the screen lock is requested again when the page becomes visible. All choices live in localStorage `nightowl-bedside-v1` on that device; a damaged copy falls back to defaults. The Cover look is chosen for a screen at most 520 px on its long side and nearly square: a GUESS, not checked on a real flip phone.
- `/api/status` gained `since_awake_min` (minutes since the end of an awake stretch of 3+ minutes in this sock session).
- Sign-in: the cookie is SameSite=Lax (was Strict, which hides the cookie when a link or notification opens NightOwl, so the sign-in page showed even when signed in), and the sign-in page goes straight in if the sign-in is valid. Existing cookies keep their old setting until the next sign-in. Cause for the report of repeated sign-ins is a hypothesis, not confirmed.
- Log lines for errors now end with the error type, its first line and where it happened, e.g. "Error handling request from ... [ConnectionResetError: ... at x.py:12]", because two such lines on 2026-12-15 had no way to say why. Not yet seen again after this change.
- Body-position code `bp` and the unlabeled sock fields (sock_conn, signal scale) are still stored unchanged (plus `raw`) so their meaning can be checked later. On the night of 2026-12-14 code 4 was the most common calm asleep code (223 readings, average movement 0.28) and the baby was reported on the back most of that night, which makes 4 a candidate for "back": not labeled, needs more nights.

## 0.13.0 adds (includes the 0.12.1 speaker-test fix below)

Built without a mockup at the user's request. NOT tried: any of it on real nights or a real speaker; every threshold below is a first guess from one baby's data.
- Live page: "Asleep · 15 min" headline, "Deep sleep" instead of "state 15", skin with "warmer/cooler than usual" and the room line, battery "on/off the charger", Monitoring time, Wakings (an awake stretch of 3+ minutes after sleep; Owlet's own rule is unknown), Last night, 10-minute heart-rate average and "in the usual range", one quiet alert line, Tonight chart from when the sock went on, light/deep/awake minutes, and a skin chart. Server side in liveinfo.py (`/api/status` gained run, monitor_start, monitoring_min, wakings, hr10, skin, last_night, room).
- Skin: usual = median asleep skin over 7 days (needs 60 readings), warmer = 2 F above it (SKIN_WARM_F), the optional alert (off by default, meta skin_alert, Alerts tab) needs 3 F above for both 10 and 30 minutes. It never sends numbers. Skin on the foot is not body temperature.
- Room temperature is typed in (room.py, room_routes.py, meta room_lo/room_hi/room_<date>): usual range in Settings, Alerts; one night's value in the Night notes card. No sensor is read.
- Sound: start rules (after asleep, when the sock goes on with a delay, at a set time) with an optional start window, stop rules (time limit up to 840 min, clock time, charger, wake) in soundrules.py / soundwhen.js; settings split into soundsettings.py. A sock already on when NightOwl starts or the sound is switched on does not count as a new start. The Night page lists each play (soundlog.py, meta sound_log, last 60).
- New alerts (bell and push, sent during quiet hours too): `sock_off` (base reporting, sock not reading for 10 minutes after being worn within 3 hours) and the optional `skin_warm`.

## 0.12.1 fixes

"Test the speaker" returned a 504 behind the proxy even though the sound played: the request waited for the speaker (connect, volume, play, up to about 30 s). The test now starts in the background and answers at once; the Sound card watches /api/sound for `playing` or `error`. Same wait still applies to the automatic start, which runs in the background already. NOT tried on a real speaker or behind the proxy.

## 0.12.0 adds
Restart gaps: each start is remembered (meta `restarts`, restarts.py), the Night page lists missing stretches of 5+ minutes and names the ones where NightOwl restarted (gapscard.js, `gaps` in /api/night), diagnostics list recent restarts. A "Back up now before updating" tip and README update steps. Owlet history gap-fill was NOT built: on the user's data history holds a few values a night (a few minutes covered at most), so it cannot repair a 1 to 3 minute gap and would only add Owlet traffic on every start.
Bug fixed: reading a request body with one read(n) call stopped early, so a 2.9 MB readings CSV imported 905 of 40,000 rows with no error. Now `webcommon.read_limited` reads it all; the same helper is used for the AI server and model-library answers. Anyone who imported a large CSV before 0.12.0 may be missing rows: import it again (existing times are skipped).
Free sounds (soundpack.py, pack_routes.py, packcard.js): two Wikimedia Commons WAV field recordings (CC0 only; four 'Gravity Sound' CC BY files were dropped because one was music, not rain: the others were unverified too, and `soundpack.retire` deletes any copy already downloaded) fetched on tap, converted to a mono 24 kHz ten-minute loop with blended ends, kept as sounds/pack-<id>.wav in the config folder. The list was checked by hand on 2026-12-14 (author, license, size and that each is plain PCM WAV, read from the first 4 KB only); it will go stale, so update CHECKED when it is re-checked. Thunder recordings were left out on purpose (a startle risk). No CC0 or CC BY ocean recording was found, so ocean stays generated. Downloads allow only upload.wikimedia.org over https, no redirects, 60 MB, and must be a WAV.
Stricter "asleep" (settled.py, 0.12.0): on real data the sock's own asleep flag marked about 26% of high-movement readings as asleep, so the sound, events and MQTT sensor now call it asleep only when the flag says so AND movement is 10 or less AND (when there are 30+ awake readings in the last 36 h) the heart rate is at least 8 below the awake median AND readings are steady (a hole over 150 s restarts the clock) AND the sock is off the charger. Doubt counts as not asleep, so the sound may start later than before. Default wait is now 10 minutes (was 5). The Live page and the sleep totals still use the sock's own flag; they were not changed. The thresholds (MOVE_MAX, HR_MARGIN, MAX_GAP) were set from one baby's data and are untested on real nights.
NOT tried: the page against a real restart on the NAS; a real download from Wikimedia (tests use a local fake server, and the files were never downloaded in full, so the converter was tested on made-up WAVs of the same format and size, not the real recordings); how any of them sound or loop on a real speaker.

## 0.11.1 fixes
Failed tests (speaker, push address, AI explanation, event address) answered HTTP 502, and Cloudflare replaced that with its own error page, so the reason was never shown. They now answer 424, the page shows a plain line if it ever gets an HTML error page, and a failed speaker test is logged. The speaker message now says to check the address (a router or the wrong device will not answer). Also: the Sound preview played over itself (a second preview, or a new pick, did not stop the first, and a redraw lost track of it). Now one preview at a time, a new pick switches a playing preview, a redraw or section change stops it, and it ends by itself after 30 seconds. Rain, fan and ocean were nearly the same as white noise or each other in measurements, so they were remade (rain is ringing drops, fan has hum tones, ocean swells from near silence); a test now checks the sounds differ and never clip. NOT tried: a real speaker, so the reason for the first failed test is still unknown, and I have not listened to any sound, so "different" is measured, not heard.

## 0.11.0 adds
Nursery sound (noise.py makes white/pink/brown/fan/ocean/rain/heartbeat as WAV files in the config folder; cast.py talks to a Cast speaker by typed address with pychromecast; sound.py is the settings and the loop; sound_routes.py serves files at /sound/<secret>/). Events to other apps (events.py, event_routes.py), quiet hours (nudges.in_quiet), morning summary (morning.py), automatic backup (autobackup.py), stay signed in (sessions saved in a `sessions` table as hashes, session_routes.py), `settled.py` (shared "asleep for N minutes" rule), MQTT "Asleep" sensor. New dependency: pychromecast (brings zeroconf, protobuf, casttube). CSP now allows `media-src 'self'` for the preview.
Behavior change: sign-ins now survive restarts, so the first update to 0.11.0 signs everyone out once and later updates do not. Not built: a free sound pack (no source checked for license), lullabies, a read-only family link, feeding buttons.
NOT tried: any real speaker (connect, volume, loop, stop by hand), whether the sounds are pleasant or loud enough, loop gaps, whether the speaker accepts the CORS headers, a real webhook receiver, Home Assistant, real phones for quiet hours and the summary message, a container run with the new dependency.
Dependencies: pinned like the rest; a request to let dependencies update without a NightOwl release is open (see the conversation).

## 0.10.2 adds
Per-release file addresses (/static/v/<version>/, /themes/v/<version>/) and an update bar (updatebar.js) with a Reload button. Reason: Cloudflare was overriding no-cache with a 4 hour max-age, so updates did not show. The first load after upgrading from 0.10.1 or older may still need a hard refresh once, because those pages hold old files and no update bar. NOT tried: through the real Cloudflare, on a phone, the Home Screen app.

## 0.10.1 added
Keys with the summaries scope can read /api/access/rhythm (rhythm and week changes). Notes and body-position data were already in diagnostics.

## 0.10.0 added
Sleep and feeding rhythm card on Trends (rhythm.py, /api/rhythm). Wake-up = 10+ min awake between sleep stretches, usual wake = same time on 30%+ of nights within 45 min; thresholds are constants at the top of rhythm.py to tune by trial. Checked on made-up nights only. NOT tried: real nights, whether the sock's awake reading matches real feedings.

## 0.9.0 added
Settings layout: collapsible cards with status lines (fold.js), labeled fields, short help with More, sticky section bar with status dots and a remembered section (localStorage, not health data), Save-on-change and a Saved toast, Danger zone for key revoke. Checked in the in-app browser only. NOT tried: a real phone, the Insights/Data/Access sections after the change beyond loading.

## 0.8.0 added
Settings page (Device renamed, five sections), Web Push phone notifications (new dependency `cryptography`; sw.js; vapid.pem in the config folder; push_subs and notices tables), the bell, and a rejected-login alert. Encryption checked against an independent library (http_ece) and by round trip. NOT tried: delivery to a real phone (Android battery saver, iPhone Home Screen), the real FCM/Apple services, the container build with the new dependency.

## 0.7.0 added
Night notes and tags, what-changed-this-week, phone nudges (ntfy style, off), CSV export/import and database backup, skin-unit check, month picture card, MQTT/Home Assistant publisher (off unless NIGHTOWL_MQTT_HOST), OWLET_SOCK to pick a sock. Tested offline plus a browser check on made-up nights. NOT tried: a real push service, a real broker or Home Assistant, a second sock, a real thermometer check, real downloads of the CSV/backup, real phone. Side-by-side babies are not built (run two copies).

## 0.6.0 added
Model update check with a kept backup copy and go-back (manual; nothing automatic; checked against the real library once: reported up to date for an installed model, so the digest logic matches). Property-shape probe and body-position profile in access-key diagnostics, to decide the Owlet-summary import and the bp names from real data. NOT built: the summary import itself (format unknown) and bp decoding (needs real nights read through the diagnostics). A real model update/pull and the backup copy were only tested against a fake server.

## 0.5.0 added
Guided local AI setup on the Device page (find Ollama, fit labels, install with progress after confirm, test, check on real nights). Tried against one real local model (qwen2.5:7b) on made-up nights: 6 of 6 answers passed the checks after the prompt was tightened; an earlier prompt had 1 of 3 garble the age. Not tried: other models, real nights, a Docker network. No auto-swap or auto-update of models exists.

## 0.4.0 added
Material 3 look on every screen (pill bottom bar, tonal cards, switches, outlined fields; new theme names `card-raised`, `tonal-button`, `tonal-button-text`). Fix: forms no longer reset when the phone keyboard opens. Seen only in a desktop browser at phone width, not on a real phone.

## 0.3.0 added
Compare to typical for the age (off by default, birthdate kept in the database only), optional local-AI explanation (off by default, own-network addresses only, untested against a real model), version in the page footer. Heart-rate table not checked against the original manual.

## Not built
Import of Owlet's own nightly summaries, local AI recap (would ship off by default), GitHub-issue reporting option. Notes added to a past night, sound lights that adapt to the room (see 0.40.0), one camera connection shared by several viewers, room temperature on the Night and full screens.

## After updating, check
Sign in, open Device, make and revoke a test key, press Report a problem, confirm Live shows fresh readings.
After 0.41.0 also: scroll past the graph and step with its arrows; move the picture in Full screen and see whether the phone stays on for longer than its own screen timeout, at the home address too; join with a link on a second phone; "Try it on this phone" at the outside address (and look at the card again on mobile data); switch on live video and watch for a few minutes; compare two picture models at night.
