import { api, clockTime, make } from "./api.js";
import { loadFull, saveFull, held, viewFor } from "./camfullprefs.js";
import { dropButton, soundButton } from "./camsound.js";
import { cameraFeed } from "./camfeed.js";
import { camNotes, vitals } from "./camstate.js";
import { faceEl, meterBar, show as showLevel, watchLevels } from "./metercard.js";
import { panZoom } from "./pan.js";
import { stayAwake } from "./awake.js";

// Full-screen camera: a picture you can move anywhere, with one see-through panel under it. What the panel shows is chosen in Settings, Camera.
const TOOLS_MS = 4000;   // the buttons go away by themselves
const number = ([n, unit]) => { const e = make("span", `cf-num ${unit === "%" ? "oxygen" : "heart"}`, n); e.append(" ", make("small", "", unit)); return e; };

export function openFull() {
  const prefs = loadFull(), items = prefs.items, root = make("div", "cf"), stage = make("div", "cf-stage"), pic = make("div", "cf-pic"), img = make("img", ""), old = make("div", "cf-old"), warn = make("div", "cf-alert");
  const low = make("div", "cf-low"), bar = make("div", "cf-controls"), panel = make("div", "cf-panel"), listen = soundButton(), feed = cameraFeed(img, pic, () => draw()), meter = meterBar(), face = faceEl("cf-face");
  const touch = matchMedia("(pointer: coarse)").matches, hint = make("div", "cf-hint", `Drag to move · ${touch ? "pinch" : "wheel"} to zoom · double-tap to center`);
  let status = null, statusAt = 0, hideTimer = null, how = held();
  root.setAttribute("role", "dialog"); root.setAttribute("aria-label", "Camera, full screen");
  img.alt = "Camera picture";

  const ratio = () => (img.naturalWidth ? img.naturalWidth / img.naturalHeight : 16 / 9);
  const covered = () => { const p = panel.getBoundingClientRect(), r = root.getBoundingClientRect(); return panel.hidden || p.width < r.width * 0.75 ? 0 : r.bottom - p.top; };   // a panel right across the screen: the middle is the middle of what is above it
  const start = () => { const r = root.getBoundingClientRect(); return viewFor(prefs, r.width, r.height, ratio()); };
  const view = panZoom(stage, pic, { view: { z: 1, x: 0.5, y: 0.5 }, ratio, inset: covered, tapped: () => tools(!root.classList.contains("tools")),
    changed: (v) => { prefs.view[held()] = v; saveFull(prefs); wholeWord(); } });

  // One tidy panel: numbers and state, then the sound lights and the clock, then the small print.
  function draw() {
    const s = feed.state(), v = vitals(status, statusAt, items), clock = items.clock ? clockTime(Date.now() / 1000) : "", sound = items.meter && !!feed.cam?.meter;
    const print = [s.live ? "Live video" : "", v.age, ...(items.camera ? camNotes(feed.cam, clockTime) : [])].filter(Boolean).join(" · "), [what, long] = v.state.split(" · ");
    old.textContent = s.text; old.hidden = !s.text; pic.style.opacity = s.dim ? 0.35 : "";
    warn.textContent = v.alert; warn.hidden = !v.alert;   // these two are said even with the numbers switched off
    face.style.visibility = items.meter ? "" : "hidden";
    panel.classList.toggle("stale", v.stale);
    if (prefs.size === "small") {   // one line in a corner
      const line = [...v.nums.map((n) => n.join(" ")), v.state].filter(Boolean).join(" · ");
      panel.classList.add("small"); panel.replaceChildren(...(sound ? [meter.el] : []), make("span", "", line));
      panel.hidden = !prefs.stats || !(line || sound);
    } else {
      const top = make("div", "cf-top"), state = make("span", "cf-state", what), foot = make("div", "cf-foot");
      if (long) state.append(" ", make("small", "", long));
      top.append(...v.nums.map(number), state);
      foot.append(...(sound ? [meter.el] : []), make("span", "cf-clock", clock));
      panel.replaceChildren(...(v.nums.length || v.state ? [top] : []), ...(sound || clock ? [foot] : []), ...(print ? [make("div", "cf-print", print)] : []));
      panel.hidden = !prefs.stats || !panel.children.length;
    }
    view.draw();   // the panel may have grown
  }

  const chip = (label, fn, cls = "chip") => { const b = make("button", cls, label); b.onclick = () => { tools(true); fn(b); }; return b; };   // using a button keeps them on screen a little longer
  function tools(on) {
    root.classList.toggle("tools", on); clearTimeout(hideTimer);
    if (on) hideTimer = setTimeout(() => tools(false), TOOLS_MS);
  }
  const whole = chip("", () => view.set(view.whole() ? view.cover() : { z: 1, x: 0.5, y: 0.5 })), wholeWord = () => { whole.textContent = view.whole() ? "Fill the screen" : "Whole picture"; };
  const statsWord = () => (prefs.stats ? "Hide numbers" : "Show numbers");
  const night = chip("☾ Night", () => { close(true); import("./bedside.js").then((m) => m.startBedside({ camera: true })); }, "chip on");   // stays in full screen: the Night screen takes over
  bar.append(listen, night, whole, chip(statsWord(), (b) => { prefs.stats = !prefs.stats; saveFull(prefs); b.textContent = statsWord(); draw(); }), chip("Exit", () => close()));
  listen.addEventListener("click", () => tools(true));

  const look = () => api("/api/camera", undefined, 8000).then(feed.next).catch(() => {}).then(draw);
  const read = () => api("/api/status", undefined, 15000).then((s) => { status = s; statusAt = Date.now(); }).catch(() => {}).then(draw);
  function close(stay = false) {
    timers.forEach(clearInterval); stopLevels(); feed.close(); letSleep(); clearTimeout(hideTimer); dropButton(listen);
    document.removeEventListener("fullscreenchange", onFs); document.removeEventListener("keydown", onKey); document.removeEventListener("visibilitychange", back); removeEventListener("resize", turned);
    if (document.fullscreenElement && !stay) document.exitFullscreen().catch(() => {});
    root.remove();
  }
  const onFs = () => { if (!document.fullscreenElement) close(); };
  const onKey = (e) => { if (e.key === "Escape") close(); else if (view.key(e.key)) e.preventDefault(); };
  const back = () => { if (!document.hidden) { draw(); look(); read(); } };
  const turned = () => { if (how !== held()) { how = held(); view.set(start(), false); wholeWord(); } else view.draw(); };

  pic.append(img); low.append(bar, panel);
  root.append(stage, old, warn, face, hint, low); stage.append(pic);
  document.body.append(root);
  img.addEventListener("load", () => view.draw());   // its shape is known now
  document.documentElement.requestFullscreen?.({ navigationUI: "hide" }).then(() => document.addEventListener("fullscreenchange", onFs)).catch(() => {});   // iPhones do not allow this; the page still covers the screen
  document.addEventListener("keydown", onKey); document.addEventListener("visibilitychange", back); addEventListener("resize", turned);
  const letSleep = stayAwake(root);   // the screen stays on while this is open
  const stopLevels = watchLevels((l) => { showLevel(meter, face, l); }, () => items.meter && !document.hidden && (!feed.cam || feed.cam.meter));
  const timers = [setInterval(look, 5000), setInterval(read, 15000)];
  draw(); view.set(start(), false); wholeWord(); tools(true); look(); read();
}
