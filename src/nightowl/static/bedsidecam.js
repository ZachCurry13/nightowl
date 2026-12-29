// The camera on the Bedside screen: the same part of the picture as in Full screen, in the screen's own color, and the five sound lights. It asks for nothing unless one of the two is shown.
import { api, make } from "./api.js";
import { cameraFeed } from "./camfeed.js";
import { loadFull, viewFor } from "./camfullprefs.js";
import { levelAsker, meterBar } from "./metercard.js";
import { faceShown } from "./meterlogic.js";
import { place } from "./pan.js";

const CRY_S = 120;   // crying the server noted this long ago still counts as now
const LOOK_MS = 5000;

// changed() is called when there is something new to show.
export function bedsideCamera(changed) {
  const picture = make("div", ""), pic = make("div", "cf-pic"), img = make("img", ""), old = make("div", "cf-old"), sound = make("div", ""), meter = meterBar(), full = loadFull(), feed = cameraFeed(img);
  let want = { cam: false, sound: false }, cam = null, level = null, timers = [];
  img.alt = "Camera picture"; pic.append(img); picture.append(pic, old); sound.append(meter.el);

  const look = () => { if (!document.hidden) api("/api/camera", undefined, 8000).then((d) => { cam = d; if (want.cam) feed.next(d); }).catch(() => {}).then(changed); };
  const ask = levelAsker((l) => { const was = faceShown(level); level = l; meter.set(l); meter.el.hidden = !l.on; if (faceShown(l) !== was) changed(); });
  img.addEventListener("load", changed);

  const crying = (now = Date.now()) => faceShown(level) || !!(cam?.last?.cry && now / 1000 - cam.last.cry.ts < CRY_S);
  const metered = () => !!(cam?.on && cam.meter);
  const stop = () => { timers.forEach(clearInterval); timers = []; };
  return {
    crying, stop,
    hears: () => !!(cam?.on && cam.rtsp),   // there is sound to listen to
    // Which of the two items are on right now; switches the asking on and off with them.
    show(next) {
      const on = next.cam || next.sound, was = want.cam || want.sound;
      want = next;
      if (on && !was) { timers = [setInterval(look, LOOK_MS), setInterval(() => { if (!document.hidden && metered()) ask(); }, 1000)]; look(); }
      if (!on && was) { stop(); cam = level = null; }
    },
    // The element for an item, or null when the camera has nothing for it.
    element: (id) => (id === "cam" ? (cam && !cam.on ? null : picture) : metered() ? sound : null),
    // how: "tall" or "wide", the way the screen is held (it can also be turned by a setting).
    draw(how) {
      const s = feed.state(), w = picture.clientWidth, h = picture.clientHeight;
      old.textContent = s.text; old.hidden = !s.text; img.style.opacity = s.dim ? 0.35 : "";
      if (!w || !h) return;
      const ratio = img.naturalWidth ? img.naturalWidth / img.naturalHeight : 16 / 9, p = place(w, h, ratio, viewFor(full, w, h, ratio, how));
      Object.assign(pic.style, { width: `${p.width}px`, height: `${p.height}px`, transform: `translate(${p.left}px, ${p.top}px)` });
    },
  };
}
