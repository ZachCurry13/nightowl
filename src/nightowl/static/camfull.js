import { api, clockTime, make } from "./api.js";
import { savedView } from "./camview.js";
import { loadFull, saveFull } from "./camfullprefs.js";
import { dropButton, soundButton } from "./camsound.js";
import { cameraFeed } from "./camfeed.js";
import { camNotes, vitals } from "./camstate.js";
import { faceEl, meterBar, show as showLevel, watchLevels } from "./metercard.js";

// Full-screen camera: the picture fills the screen with small see-through stats on top. What shows is chosen in Settings, Camera, and kept on this device.
const part = (cls, ...nodes) => { const e = make("div", `cf-part ${cls}`); e.append(...nodes); return e; };
const number = ([n, unit]) => { const e = make("span", "cf-num", n); e.append(" ", make("small", "", unit)); return e; };

export function openFull() {
  const prefs = loadFull(), items = prefs.items, root = make("div", "cf"), img = make("img", "cf-img"), stats = make("div", "cf-stats"), old = make("div", "cf-old"), bar = make("div", "cf-controls"), listen = soundButton();
  const feed = cameraFeed(img), meter = meterBar(), face = faceEl("cf-face"), v = savedView();   // the same zoom and position chosen on Live
  let status = null, statusAt = 0, hideTimer = null, lock = null, open = true;
  meter.el.classList.add("cf-meter");
  img.alt = "";
  // Whole picture (default): nothing cropped, with the zoom saved on Live. Fill: crops to the screen's shape, which on a phone held upright keeps only a narrow slice of the picture.
  if (prefs.fit === "fill") Object.assign(img.style, { objectFit: "cover", objectPosition: `${v.x * 100}% ${v.y * 100}%` });
  else { img.classList.add("cf-whole"); Object.assign(img.style, { transformOrigin: `${v.x * 100}% ${v.y * 100}%`, transform: `scale(${v.z})` }); }   // zoom about a point of the picture itself, inside a 16:9 box centered on screen

  function draw() {
    const s = feed.state(), { nums, right, alert, stale } = vitals(status, statusAt, items), notes = items.camera ? camNotes(feed.cam, clockTime).join(" · ") : "";
    old.textContent = s.text; old.hidden = !s.text; img.style.opacity = s.dim ? 0.35 : "";   // said even with the stats off
    meter.el.style.visibility = face.style.visibility = items.meter && prefs.stats ? "" : "hidden";
    stats.replaceChildren(); stats.classList.toggle("stale", stale); stats.hidden = !prefs.stats;
    const warn = alert ? [make("div", "cf-alert", alert)] : [];
    if (prefs.size === "small") {   // one line in a corner
      const one = [...nums.map((n) => n.join(" ")), ...right.slice(0, 1)].join(" · ");
      return stats.append(...warn, ...(one ? [part("cf-min", make("span", "", one))] : []));
    }
    if (nums.length || right.length) {
      const numbox = make("span", "cf-nums"), side = make("span", "cf-r");
      numbox.append(...nums.map(number)); side.append(...right.map((t, i) => make("div", i ? "cf-dim" : "", t)));
      stats.append(part("cf-top", numbox, side));
    }
    stats.append(...warn);   // right under the top bar
    if (notes || items.clock) stats.append(part("cf-bot", make("span", "", notes), make("span", "", items.clock ? clockTime(Date.now() / 1000) : "")));
  }

  const look = () => api("/api/camera", undefined, 8000).then(feed.next).catch(() => {}).then(draw);
  const read = () => api("/api/status", undefined, 15000).then((s) => { status = s; statusAt = Date.now(); }).catch(() => {}).then(draw);
  const keepOn = () => navigator.wakeLock?.request("screen").then((l) => { open ? (lock = l) : l.release(); }).catch(() => {});   // keep the screen on while it is open
  function controls(on) {
    bar.classList.toggle("on", on);
    clearTimeout(hideTimer);
    if (on) hideTimer = setTimeout(() => controls(false), 4000);
  }
  function close() {
    open = false;
    timers.forEach(clearInterval); stopLevels(); clearTimeout(hideTimer); dropButton(listen); lock?.release?.().catch(() => {});
    document.removeEventListener("fullscreenchange", onFs); document.removeEventListener("keydown", onKey); document.removeEventListener("visibilitychange", back);
    if (document.fullscreenElement) document.exitFullscreen().catch(() => {});
    root.remove();
  }
  const onFs = () => { if (!document.fullscreenElement) close(); };
  const onKey = (e) => { if (e.key === "Escape") close(); };
  const back = () => { if (!document.hidden) { keepOn(); draw(); look(); read(); } };   // the phone lets go of the screen lock when another app is used
  const chip = (label, fn) => { const b = make("button", "chip", label); b.onclick = () => fn(b); return b; };
  bar.append(listen, chip(prefs.stats ? "Stats on" : "Stats off", (b) => { prefs.stats = !prefs.stats; saveFull(prefs); b.textContent = prefs.stats ? "Stats on" : "Stats off"; draw(); }), chip("Exit", close));
  bar.addEventListener("click", (e) => { e.stopPropagation(); if (open) controls(true); });   // a button keeps the buttons on screen a little longer
  root.onclick = () => controls(!bar.classList.contains("on"));
  const box = make("div", "cf-box"); box.append(img);
  root.append(prefs.fit === "fill" ? img : box, old, stats, meter.el, face, bar);
  document.body.append(root);
  root.requestFullscreen?.().then(() => document.addEventListener("fullscreenchange", onFs)).catch(() => {});   // iPhones do not allow this; the page still covers the screen
  document.addEventListener("keydown", onKey); document.addEventListener("visibilitychange", back);
  keepOn(); look(); read();
  const stopLevels = watchLevels((l) => showLevel(meter, face, l), () => items.meter && !document.hidden && (!feed.cam || feed.cam.meter));
  const timers = [setInterval(look, 5000), setInterval(read, 15000)];
}
