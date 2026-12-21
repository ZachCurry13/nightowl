import { make } from "./api.js";

// Newest first. Plain words, no setup details. A test checks the first entry matches the running version, so add one with every release.
export const NEWS = [
  { v: "0.37.1", items: ["Live: on a phone, a finger on the camera picture now scrolls the page instead of getting stuck. To move a zoomed-in picture, press Move picture first, then drag, and press Done moving when finished."] },
  { v: "0.37.0", items: ["Crying detection (off by default): a small sound model that runs on the NightOwl computer scores the camera's sound about every 20 seconds and puts a red dot on the night chart when it sounds like a baby crying. An optional phone notification follows two such listens in a row (at most one every 10 minutes). A test button in Settings, Camera, Crying detection shows the score so you can set the limit for your room. It is a guess, not an alarm: it will miss some crying and flag some noises. The sound is never saved or sent anywhere.", "Full screen: the picture is centered on the screen and a saved zoom stays inside the picture."] },
  { v: "0.36.1", items: ["Full screen: the picture is now centered on the screen and a saved zoom stays inside the picture, instead of pushing it up and off center."] },
  { v: "0.36.0", items: ["An offline copy of the app: the app now keeps its own page and script files on the device, so when NightOwl or the outside address cannot be reached it still opens and shows the last readings it saved, not an error page. It tries the network first and never keeps readings or pictures. It needs https and one visit while online. Turn it off in Settings, Access, Offline copy of the app.", "Full screen: fixed. The picture is now shown whole by default (the crop I made the default in 0.35.0 cut away most of it on a phone held upright). \"Fill the screen\" is an option in Settings, Camera, Full screen view."] },
  { v: "0.35.0", items: ["Camera, Position check: a Picture check test button sends the picture the camera shows now to your own AI server and shows its answers (baby in the crib, position, and with the extra switch: face covered, blanket, other things in the crib). Nothing is saved. Use it to judge the model on your own nursery before trusting it.", "Full screen: the picture now fills the whole screen (choose Show the whole picture in Settings, Camera, Full screen view to see it uncropped). The stats are in a slim bar at the top and bottom. With no reading, it says why in one line instead of dashes, and only real alerts are red."] },
  { v: "0.34.0", items: ["Camera, Movement and sound: choose how often a movement note can be written, from every 5 seconds to every 2 minutes (it was fixed at one a minute). Loud-sound notes stay at one a minute."] },
  { v: "0.33.1", items: ["Trends: tapping a bar now shows its figure (for example \"Dec 15, Time asleep: 10.8h\") instead of jumping to that night. An \"Open this night\" link in the same note takes you there."] },
  { v: "0.33.0", items: ["Camera, Movement and sound: a Movement test shows what NightOwl sees every 2 seconds, as bars against the line that counts as movement, so you can tune it in the room.", "A sensitivity setting, and an option to count only the part of the picture you have zoomed in on (the crib), not the whole room.", "Movement from pictures now also counts how much of the area changed, not only the average, so a small baby moving a little is more likely to be noticed. The default is a first guess: use the test to check it."] },
  { v: "0.32.0", items: ["Camera: a Full screen button on Live opens the picture across the whole screen with small see-through stats on top. Tap for Listen, Stats on/off and Exit. In Settings, Camera, Full screen view, choose what shows (heart rate, oxygen, sleep, how old the reading is, camera notes, clock, alerts) and whether the stats are small. Each phone keeps its own choice.", "Live: the camera is near the top, with its latest note under the status line; a Refresh button; Quick marks (Asleep, Woke, Feeding) are big and the rest are behind More marks; a bar shows where his heart rate sits in his usual asleep range; Tonight and last night side by side; bigger numbers; the skin chart is folded until you open it."] },
  { v: "0.31.0", items: ["Settings: a new Camera tab holds everything about the camera: setup, on and off, pause, smaller stream, movement and sound, position check, pause on the charger, webhook, and Remove camera.", "Live: the camera card is now just the picture, zoom, Listen and Pause, with a link to Camera settings. If the camera has a problem it says so and opens the right place."] },
  { v: "0.30.0", items: ["Live: active alerts now sit right under the status line, not below the marks and camera.", "Live: when the last reading is more than 3 minutes old the big numbers are dimmed, and the \"updated ... ago\" text keeps counting between refreshes.", "Live: the page refreshes as soon as you come back to it.", "Camera: NightOwl only takes pictures while a page is looking at the camera card (or when movement by pictures or the position check needs one), so the camera is left alone otherwise."] },
  { v: "0.29.0", items: ["Camera: a switch to pull the camera's smaller second stream instead of the main one. It is lighter on the camera and its Wi-Fi, but lower resolution. Off by default."] },
  { v: "0.28.3", items: ["Camera: pressing Connect now adds and switches on the camera as soon as a picture comes back, with no extra confirm step. If it is the wrong camera, use Remove camera."] },
  { v: "0.28.2", items: ["Camera setup now asks the camera itself where its video streams are (ONVIF, the way UniFi Protect does) before guessing, remembers the port, tries UDP if TCP is dropped, and reports what ONVIF said."] },
  { v: "0.28.1", items: ["Camera setup now says what happened on each try (no answer, login refused, connection dropped, no stream at that address) instead of one general message, and the first stream try waits longer for a slow Wi-Fi link."] },
  { v: "0.28.0", items: ["Camera: movement now comes from the camera's own motion events (ONVIF, using the camera's stream login) when it offers them, and falls back to comparing pictures when it does not. The camera card says which one is in use."] },
  { v: "0.27.1", items: ["Camera setup: a refused login on the camera's web page no longer stops it from trying the video stream, so cameras that use a different login for the stream (such as Thingino) can connect."] },
  { v: "0.27.0", items: ["Camera: zoom in and drag the picture to put the baby in view; the zoomed view is remembered on each device.", "Camera: a Listen button plays the camera's sound live, a few seconds behind (needs a camera stream with sound).", "Settings, Access: a local address for this device. While you are on a different address, a bar offers to switch to it, so at home or on the VPN nothing goes through the internet."] },
  { v: "0.26.0", items: ["Camera: the optional AI check now says how he lies (back, stomach, side, moving, or crib empty) instead of describing the picture, and the camera card shows how those words line up with the sock's position code.", "Camera: an optional webhook that tells another system (for example a UniFi alarm trigger) when a baby is in the crib or it is empty. Off until you enter an address."] },
  { v: "0.25.0", items: ["Camera: a Pause camera button, and an optional switch to pause the camera while the sock is on the charger (it starts again by itself when the sock is off the charger)."] },
  { v: "0.24.1", items: ["Sound, start \"when the sock is put on\": it now needs 3 good readings in a row and 15 quiet minutes after any charging reading, so the dock can no longer start the music. The first session after NightOwl starts with no sock on now counts too."] },
  { v: "0.24.0", items: ["Camera: add a standard ONVIF or RTSP camera (such as one running Thingino) from the Live page in three steps. It shows a picture, notes movement and loud sound on the night chart, and can describe the picture with your local AI. Off until you add it.", "More averages: wakings per night, awake time in the night and sleeping heart rate on the Night page and Trends.", "Docker: the app now needs network_mode: host to find cameras on its own (see the README)."] },
  { v: "0.23.0", items: ["Position test: 3 and 4 minute holds only, more time to settle after each move, moving readings ignored, a code needs 4 calm readings to count, and left and right side are repeated so the same position can be compared with itself."] },
  { v: "0.22.0", items: ["Live note card: Feeding and Done feeding buttons. A feeding counts as awake in the totals, wakings and charts.", "Live note card: tap Left foot or Right foot when you put the sock on. It replaces the odd/even date guess for that night."] },
  { v: "0.21.0", items: ["Sleep between wakings: the Night page shows the average and longest stretch he slept before waking, Trends has a chart of it per night, and Live (Last night) shows the average."] },
  { v: "0.20.0", items: ["Trends: the Bedtime and Wake time bar charts are replaced by one Sleep schedule card: when he is usually asleep, how much bedtime and wake time vary, and a dot for each night. Tap a dot to open that night."] },
  { v: "0.19.0", items: ["Live has a \"Note what's happening\" card: tap Rocking, Asleep, He woke or which way he is lying. It changes nothing by itself; it is how NightOwl learns how the sock reads him.", "NightOwl now makes its own asleep or awake guess. The Sleep tile says so when it disagrees with the sock, and the night chart shows it as a second strip. The sock's state is still the one used everywhere else.", "Your notes appear as dots on the night chart."] },
  { v: "0.18.0", items: ["The night chart has a Restlessness panel (movement the sock reports), on Live, Night and shared nights.", "Behind the scenes: the diagnostics now list what the sock reported before each recent waking, so a \"he may be waking up\" notice can be checked against real nights first."] },
  { v: "0.17.0", items: ["The Live page is grouped: Right now, Tonight so far, Last night.", "The heart rate tile has a small line of the last half hour.", "While he is awake, the heart rate note no longer says above or below usual (that range is for sleep).", "The night chart now has three stacked panels (heart rate, oxygen, sleep) on one time axis, on Live, Night and shared nights.", "This What's new list."] },
  { v: "0.16.2", items: ["Tapping a night chart at an awake moment says \"awake\", not \"awake sleep\".", "Trend chart times are no longer cut off on the left."] },
  { v: "0.16.1", items: ["Position test: the countdown works, with a big timer, a beep and a buzz when it is time to move him, and 3 minutes per step by default."] },
  { v: "0.16.0", items: ["Settings, Device, While the sock is charging: keep checking, check every 5 minutes, or stop until a set time.", "A log of the times readings stopped."] },
  { v: "0.15.2", items: ["Shared night links load their newest files straight away."] },
  { v: "0.15.1", items: ["Shared night links show the tiles, restlessness and skin temperature charts."] },
  { v: "0.15.0", items: ["Guided Position test, left and right foot split, and a list of which sock fields change."] },
];
const KEY = "nightowl-seen";
const seen = (v) => { try { return v === undefined ? localStorage.getItem(KEY) : localStorage.setItem(KEY, v); } catch { return null; /* private mode */ } };

export function openNews() {
  const box = make("div", "card"), ov = make("div", "overlay"), close = make("button", "primary", "Close");
  ov.setAttribute("role", "dialog"); ov.setAttribute("aria-modal", "true"); ov.setAttribute("aria-label", "What's new");
  close.onclick = () => ov.remove(); ov.onclick = (e) => { if (e.target === ov) ov.remove(); };
  box.style.cssText = "max-height:80vh;overflow:auto;width:min(480px,100%)";
  box.append(make("h2", "", "What's new"));
  for (const n of NEWS) { box.append(make("h3", "", n.v)); const ul = make("ul", "sub"); for (const t of n.items) ul.append(make("li", "", t)); box.append(ul); }
  box.append(close); ov.append(box); document.body.append(ov);
}

// After an update, say so once. The first ever visit just records the version.
export function announce(version) {
  if (!version) return;
  const last = seen();
  seen(version);
  if (!last || last === version) return;
  const bar = make("div", "update-bar"), open = make("button", "primary", "What's new");
  bar.setAttribute("role", "status");
  open.onclick = () => { bar.remove(); openNews(); };
  bar.append(make("span", "", `Updated to ${version}.`), open);
  document.body.append(bar); setTimeout(() => bar.remove(), 20000);
}
