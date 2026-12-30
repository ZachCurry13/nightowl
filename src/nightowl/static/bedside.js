// Bedside screen: black background, the items you choose (the camera too), kept on and drifting a little so no pixel stays lit in one spot.
import { $, api } from "./api.js";
import { stayAwake } from "./awake.js";
import { bedsideCamera } from "./bedsidecam.js";
import { COLORS, current, load, save } from "./bedsideprefs.js";
import { draw, levelOf } from "./bedsideview.js";
import { alertText } from "./hero.js";
import { openSettings } from "./bedsideset.js";
import { soundButton } from "./camsound.js";

const OFFSETS = [[0, 0], [7, -5], [-5, 7], [-7, -4], [4, 6], [-4, -7]];
let prefs = load(), status = null, timers = [], letSleep = null, camera = null, normal = null, open = false;
let alertSince = 0, lastAlert = "", touched = 0, peekUntil = 0, controlsUntil = 0, drift = 0, seen = "";
const theme = () => document.querySelector('link[href^="/themes/"]');

function layout() {   // turn the picture sideways by a setting, whatever the phone's own rotation is
  const look = current(prefs), rot = $("#b-rot");
  const deg = look.rot === "land" ? (innerHeight > innerWidth ? 90 : 0) : +look.rot;
  const sideways = deg === 90 || deg === 270;
  Object.assign(rot.style, sideways
    ? { width: "100vh", height: "100vw", transform: `translate(-50%, -50%) rotate(${deg}deg)` }
    : { width: "100vw", height: "100vh", transform: "translate(-50%, -50%)" });
  $("#b-stage").dataset.wide = String(sideways ? innerHeight > innerWidth : innerWidth >= innerHeight);
}

export function render() {
  if (!open) return;
  const look = current(prefs), now = Date.now(), has = (id) => look.items.some((i) => i.id === id && i.on);
  camera.show({ cam: has("cam"), sound: has("sound") });
  const crying = camera.crying(now), alert = [crying && "Crying", status && alertText(status)].filter(Boolean).join(" · ");
  if (alert !== lastAlert) { lastAlert = alert; alertSince = now; }
  if (crying) touched = now;   // it stays bright for as long as it lasts
  const key = `${status ? levelOf(status) : ""}|${alert}`;
  if (key !== seen) { seen = key; touched = now; }   // a change (a stir, an alert) brightens the screen
  const previewing = $("#b-set").classList.contains("peek");   // the brightness slider is held: show its real value, not an alert's or a dimmed one
  const dimmed = !previewing && look.dim > 0 && now - touched > look.dim * 1000 && now > controlsUntil;
  const link = theme(), href = link.getAttribute("href").replace(/[^/]+$/, `${COLORS[look.color]}.css`);   // the same folder: its address holds the release number
  if (link.getAttribute("href") !== href) link.setAttribute("href", href);
  const stage = $("#b-stage");
  stage.style.setProperty("--k", look.scale / 100);
  stage.style.setProperty("--bright", (dimmed ? Math.max(0.12, look.bright / 100 * 0.35) : look.bright / 100));
  const [dx, dy] = look.drift ? OFFSETS[drift % OFFSETS.length] : [0, 0];
  $("#b-drift").style.transform = `translate(${dx}px, ${dy}px)`;
  const a = $("#b-alert");
  a.textContent = alert ? `⚠ ${alert}` : "";
  a.hidden = !alert;
  a.style.opacity = now - alertSince < 120000 ? 1 : Math.max(0.7, look.bright / 100);   // full brightness when it appears, then at least 70% so it stays easy to see without lighting the whole screen
  a.style.transform = `translate(${dx}px, ${dy}px)`;
  $("#b-controls").hidden = now >= controlsUntil;
  listen.hidden = !camera.hears();
  layout();
  if (status) draw($("#b-items"), look, status, now < peekUntil, camera);
  camera.draw(stage.dataset.wide === "true" ? "wide" : "tall");
}

async function tick() {
  try { status = await api("/api/status"); } catch { status = { ...(status || {}), latest: null, state: "error", detail: "Can't reach NightOwl." }; }
  render();
}

function tap() {   // a tap shows everything (and the buttons) for ten seconds and brightens the screen
  touched = Date.now(); peekUntil = controlsUntil = touched + 10000;
  goFull();   // a swipe can leave full screen; a tap puts it back
  render();
  timers.push(setTimeout(render, 10100));
}

async function goFull() {   // hides the browser's own bars (and, on Android, the status and navigation bars); needs a tap, and the phone may not allow it
  try { if (current(prefs).full && !document.fullscreenElement) await document.documentElement.requestFullscreen({ navigationUI: "hide" }); } catch { /* not allowed here: the bars stay */ }
}

// camera: started with Night in the full-screen camera, so it opens the look that has the camera in it.
export function startBedside({ camera: withCamera = false } = {}) {
  prefs = load(); prefs.forced = withCamera ? "Camera" : null; open = true;
  normal = normal || theme().getAttribute("href");
  camera = bedsideCamera(render);
  $("#bedside").hidden = false;
  letSleep = stayAwake($("#bedside"));
  goFull(); render(); tick();   // nothing waits for the browser's full screen: it may never answer
  timers = [setInterval(tick, 15000), setInterval(() => { drift++; render(); }, 30000), setInterval(render, 5000)];
}

export function stopBedside() {
  open = false; timers.forEach((t) => { clearInterval(t); clearTimeout(t); }); timers = [];
  $("#bedside").hidden = true;
  if (normal) theme().setAttribute("href", normal);
  camera?.stop(); letSleep?.();
  if (document.fullscreenElement) document.exitFullscreen().catch(() => {});
}

const listen = soundButton();   // hear the camera from here too, when it has sound
$("#b-controls").prepend(listen);
$("#b-stage").addEventListener("click", (e) => { if (!e.target.closest("button")) tap(); });
$("#bedside-off").addEventListener("click", stopBedside);
$("#bedside-set").addEventListener("click", () => { controlsUntil = Date.now() + 600000; openSettings(prefs, () => status, (done) => { save(prefs); if (done) { controlsUntil = Date.now() + 3000; timers.push(setTimeout(render, 3100)); } render(); }); });
addEventListener("resize", () => open && render());
