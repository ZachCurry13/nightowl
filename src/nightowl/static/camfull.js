import { api, make } from "./api.js";
import { savedView } from "./camview.js";
import { loadFull, saveFull } from "./camfullprefs.js";
import { soundControl } from "./camsound.js";
import { heroState } from "./live.js";
import { alertText } from "./bedsideview.js";
import { ago, num } from "./format.js";
import { faceEl, meterBar, show as showLevel, watchLevels } from "./metercard.js";

// Full-screen camera: the picture fills the screen with small see-through stats on top. What shows is chosen in Settings, Camera, and kept on this device.
const clock = (t) => new Date(t).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
const part = (cls, ...nodes) => { const e = make("div", `cf-part ${cls}`); e.append(...nodes); return e; };
const num2 = (v, unit) => { const e = make("span", "cf-num", num(v)); e.append(" ", make("small", "", unit)); return e; };

export function openFull() {
  const prefs = loadFull(), root = make("div", "cf"), img = make("img", "cf-img"), stats = make("div", "cf-stats"), bar = make("div", "cf-controls"), sound = soundControl();
  let status = null, cam = null, hideTimer = null, lock = null, timers = [], level = null;
  const meter = meterBar(), face = faceEl("cf-face");
  meter.el.classList.add("cf-meter");
  const vis = () => { meter.el.style.visibility = face.style.visibility = prefs.items.meter && prefs.stats && level ? "" : "hidden"; };   // they follow the stats on/off switch
  img.alt = "Camera picture";
  const v = savedView();   // the same zoom and position chosen on Live
  // Whole picture (default): nothing cropped, with the zoom saved on Live. Fill: crops to the screen's shape, which on a phone held upright keeps only a narrow slice of the picture.
  if (prefs.fit === "fill") Object.assign(img.style, { objectFit: "cover", objectPosition: `${v.x * 100}% ${v.y * 100}%` });
  else { img.classList.add("cf-whole"); Object.assign(img.style, { transformOrigin: `${v.x * 100}% ${v.y * 100}%`, transform: `scale(${v.z})` }); }   // zoom about a point of the picture itself, inside a 16:9 box centered on screen

  function draw() {
    const items = prefs.items, r = status && status.latest, [cls, text, detail] = status ? heroState(status) : ["", "", ""];
    const noReading = !r || r.hr == null, stale = !r || !(status.latest_age <= 180);
    const alert = items.alert && status && cls !== "note" ? alertText(status) : "";   // "on the charger" is not an alert; only real problems and active alerts are red
    const notes = cam ? Object.entries(cam.last).filter(([, x]) => x).map(([k, x]) => `${{ motion: "movement", sound: "loud sound", cry: "crying", pose: "position" }[k]} ${clock(x.ts * 1000)}${k === "pose" ? `: ${x.value}` : ""}`).join(" · ") : "";
    const nums = [];
    if (items.hr && !noReading) nums.push(num2(r.hr, "bpm"));
    if (items.ox && r && r.ox != null) nums.push(num2(r.ox, "%"));
    const right = [], line = alert && alert === text ? detail : text;   // never say the same thing twice (as an alert and as text)
    if (status && (items.sleep || noReading) && line) right.push(line);
    if (status && status.latest_age != null && (noReading || items.updated)) right.push(`${noReading ? "Last reading" : "Updated"} ${ago(status.latest_age)}`);
    stats.replaceChildren();
    stats.classList.toggle("stale", stale);
    stats.hidden = !prefs.stats;
    vis();
    if (prefs.size === "small") {   // one line in a corner
      const one = [...nums.map((e) => e.textContent), ...right.slice(0, 1)].join(" · ");
      if (alert) stats.append(make("div", "cf-alert", alert));
      if (one) stats.append(part("cf-min", make("span", "", one)));
    } else {
      if (nums.length || right.length) { const tb = part("cf-top"), numbox = make("span", "cf-nums"), rt = make("span", "cf-r"); numbox.append(...nums); tb.append(numbox); right.forEach((t, i) => rt.append(make("div", i ? "cf-dim" : "", t))); tb.append(rt); stats.append(tb); }
      if (alert) stats.append(make("div", "cf-alert", alert));   // right under the top bar
      if ((items.camera && notes) || items.clock) stats.append(part("cf-bot", make("span", "", items.camera ? notes : ""), make("span", "", items.clock ? clock(Date.now()) : "")));
    }
  }

  const refresh = () => Promise.all([api("/api/status").then((s) => { status = s; }), api("/api/camera").then((c) => { cam = c; })]).catch(() => {}).then(draw);
  const picture = () => { img.src = `/api/camera/picture?t=${Date.now()}`; };
  function controls(on) {
    bar.classList.toggle("on", on);
    clearTimeout(hideTimer);
    if (on) hideTimer = setTimeout(() => controls(false), 4000);
  }
  function close() {
    timers.forEach(clearInterval); stopLevels(); clearTimeout(hideTimer); sound.stop(); lock?.release?.().catch(() => {}); lock = null;
    document.removeEventListener("fullscreenchange", onFs); document.removeEventListener("keydown", onKey);
    if (document.fullscreenElement) document.exitFullscreen().catch(() => {});
    root.remove();
  }
  const onFs = () => { if (!document.fullscreenElement) close(); };
  const onKey = (e) => { if (e.key === "Escape") close(); };
  const chip = (label, fn) => { const b = make("button", "chip", label); b.onclick = (e) => { e.stopPropagation(); fn(b); controls(true); }; return b; };
  const hide = chip(prefs.stats ? "Stats on" : "Stats off", (b) => { prefs.stats = !prefs.stats; saveFull({ ...prefs }); b.textContent = prefs.stats ? "Stats on" : "Stats off"; draw(); });
  bar.append(sound.button, hide, chip("Exit", close));
  sound.button.onclick = ((f) => (e) => { e.stopPropagation(); f(e); controls(true); })(sound.button.onclick);
  root.onclick = () => controls(!bar.classList.contains("on"));
  const box = make("div", "cf-box"); box.append(img);
  root.append(prefs.fit === "fill" ? img : box, stats, meter.el, face, bar);
  const stopLevels = watchLevels((l) => { level = l; showLevel(meter, face, l); vis(); });
  document.body.append(root);
  root.requestFullscreen?.().then(() => document.addEventListener("fullscreenchange", onFs)).catch(() => {});   // iPhones do not allow this; the page still covers the screen
  document.addEventListener("keydown", onKey);
  navigator.wakeLock?.request("screen").then((l) => { lock = l; }).catch(() => {});   // keep the screen on while it is open
  picture(); refresh();
  timers = [setInterval(picture, 5000), setInterval(refresh, 15000), setInterval(draw, 20000)];
}
