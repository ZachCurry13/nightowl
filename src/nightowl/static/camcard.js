import { api, clockTime, make } from "./api.js";
import { zoomable } from "./camview.js";
import { button, fail, row } from "./camsetup.js";
import { soundButton, stopSound } from "./camsound.js";
import { openFull } from "./camfull.js";
import { openPip, pipSupported } from "./campip.js";
import { cameraFeed } from "./camfeed.js";
import { liveTrouble } from "./camlive.js";
import { camNotes } from "./camstate.js";
import { faceEl, meterBar, show as showLevel, watchLevels } from "./metercard.js";

const text = (t) => make("p", "sub", t);
// What decides which screen the card shows. Everything else (new notes, an older picture) only changes words, so the picture and the sound are never interrupted.
const kind = (d) => [d.on, d.reason, d.error, d.meter, d.rtsp].join("|");

// Camera card on Live: just the picture, zoom, Listen and Pause. Setup and every switch are in Settings, Camera.
export function camCard(openSettings) {
  const card = make("div", "card"), body = make("div", ""), head = make("div", "row"), old = make("div", "cam-old"), latest = text(""), listen = soundButton();
  let shown = null, img = null, feed = null, stopLevels = null, onScreen = true, busy = false;
  head.append(make("h2", "", "Camera"), button("Camera settings ›", openSettings, "link"));
  card.append(head, body);

  // The latest word from the camera, also shown under the status line at the top of Live.
  const topLine = (t) => { const e = document.getElementById("h-cam"); if (e) e.textContent = t; };
  const draw = (...nodes) => { stopLevels?.(); feed?.close(); stopLevels = feed = null; topLine(""); body.replaceChildren(...nodes); };
  const setPaused = (paused) => api("/api/camera/settings", { paused }).then(apply).catch(fail);

  function render(d) {
    if (!d.on || d.reason) stopSound();
    if (!d.on) return draw(text("No camera set up yet. Pictures stay on your network and are not saved."), row(button("Set up a camera", openSettings, "chip on")));
    if (d.reason === "paused") return draw(text("Paused. Nothing is fetched or noted."), row(button("Turn camera on", () => setPaused(false), "chip on")));
    if (d.reason) return draw(text("Paused while the sock is on the charger. It starts again by itself."));
    if (d.error) return draw(make("h2", "", "Camera needs attention"), text(d.error), row(button("Open Camera settings", openSettings, "chip on"), ...(d.rtsp ? [listen] : [])));
    img = make("img", ""); img.alt = "Camera picture";
    const view = zoomable(img), m = meterBar(), face = faceEl("cam-face");
    view.style.position = "relative"; view.append(face, old);   // these sit over the picture
    draw(view, m.el, latest, row(button("Pause", () => setPaused(true)), ...(d.rtsp ? [listen] : []), button("Full screen", openFull), ...(pipSupported() ? [button("Float over apps", () => openPip().catch(fail))] : [])));
    feed = cameraFeed(img, img.parentElement, paint);
    if (d.meter) stopLevels = watchLevels((l) => showLevel(m, face, l), seen);
  }

  function apply(d) {
    if (kind(d) !== shown) { shown = kind(d); render(d); }
    if (feed) {
      feed.next(d);
      const notes = camNotes(d, clockTime, " at ");
      topLine(notes.length ? `Camera: ${notes.join("; ")}` : "");
      latest.textContent = [notes.length ? `Latest: ${notes.join("; ")}.` : "Nothing noticed in the last 12 hours.", ...d.trouble, liveTrouble()].filter(Boolean).join(" ");
    } else if (d.on && !d.reason) fetch("/api/camera/picture").catch(() => {});   // asking for a picture is what makes the server look again, so a camera that is back clears its own message
    paint();
  }

  function paint() {
    if (!feed) return;
    const s = feed.state();
    old.textContent = s.live ? "Live" : s.text; old.hidden = !old.textContent; old.classList.toggle("live", !!s.live); img.parentElement.style.opacity = s.dim ? 0.4 : "";
  }

  const under = () => { const night = document.getElementById("bedside"); return !!document.querySelector(".cf") || !!(night && !night.hidden); };   // Full screen or the Night screen lies over the card
  const seen = () => !document.hidden && card.offsetParent && onScreen && !under();   // pictures are only fetched while the card can be seen: each one costs the camera
  async function tick() {
    if (busy || (shown !== null && !seen())) return;
    busy = true;
    try { apply(await api("/api/camera", undefined, 8000)); }
    catch { shown === null || shown === "none" ? (shown = "none", draw(text("Camera is not available right now. Trying again..."))) : paint(); }
    busy = false;
  }
  new IntersectionObserver(([e]) => { const was = onScreen; onScreen = e.isIntersecting; if (onScreen && !was) tick(); }).observe(card);
  document.addEventListener("visibilitychange", () => { paint(); tick(); });   // back from another app: say at once how old the picture is, and get a new one
  setInterval(tick, 5000);
  tick();
  return card;
}
