// Live video in place of the still pictures, while the server is reached straight over the home network (it says so itself: cam.live). The stills stay underneath: when the video stops,
// for whatever reason, they take over and it is tried again later. There is one video for the whole page: Full screen takes it over from the card below, and gives it back.
import { make } from "./api.js";
import { viaHome } from "./home.js";
import { canStream, playStream, videoType } from "./stream.js";

const START_MS = 12000, FREEZE_MS = 4000, LATE_S = 5, ASKED_MS = 12000, STEADY_MS = 30000, WAITS = [3000, 10000, 30000, 60000];
const screens = [];
let video = null, last = null, stop = null, shown = false, began = 0, seen = 0, asked = 0, again = 0, tries = 0, watch = null, trouble = "";   // last: a video that stopped; its last frame stays until a newer picture is there

export const isLive = () => shown && Date.now() - seen < FREEZE_MS;
export const liveTrouble = () => trouble;

function place() {
  const top = screens.at(-1);
  if (!top) return;
  for (const v of [last, video]) if (v && v.parentElement !== top.pic) top.pic.append(v);
  if (video) video.play()?.catch(() => {});
}
const clearLast = () => { last?.remove(); last = null; };

function end() {
  if (!video) return;
  clearInterval(watch); stop?.(); stop = null;
  clearLast();
  if (shown) last = video; else video.remove();
  video = null; shown = false;
  screens.at(-1)?.changed();
}
function fail(why) {
  if (!video) return;
  const never = why === "kind";
  trouble = never ? "Live video does not play here: this browser cannot show the kind of video the camera sends (H.264 works everywhere). You see a picture every few seconds instead." : "";
  again = never ? Infinity : Date.now() + WAITS[Math.min(tries++, WAITS.length - 1)];
  end();
}
function check() {
  const now = Date.now();
  if (document.hidden || now - asked > ASKED_MS) return end();   // nobody is looking any more
  if (shown && now - began > STEADY_MS) tries = 0;
  if (now - (shown ? seen : began) > (shown ? FREEZE_MS : START_MS)) fail();
}

async function start() {
  const v = video = make("video", "cam-live");
  let best = -Infinity;
  v.muted = v.playsInline = true; began = Date.now();
  v.addEventListener("timeupdate", () => {
    if (video !== v || !(v.currentTime > 0)) return;
    seen = Date.now();
    const lead = v.currentTime - seen / 1000;   // a connection that is too slow falls further and further behind, and old video must not pass for live
    best = Math.max(best, lead);
    if (best - lead > LATE_S) return fail();
    if (!shown) { shown = true; trouble = ""; v.classList.add("on"); clearLast(); screens.at(-1)?.changed(); }
  });
  watch = setInterval(check, 1000);
  place();
  let r = null;
  try { r = await viaHome("/api/camera/live", undefined, true) || await fetch("/api/camera/live", { cache: "no-store" }); } catch { /* the server cannot be reached */ }
  if (video !== v) return void r?.body?.cancel();   // not wanted any more
  if (!r?.ok) return fail();
  stop = playStream(v, r, videoType, 1.5, fail);
  v.play()?.catch(() => {});
}

// A screen that shows the camera. pic: the element around its still picture; the video is laid over that. changed(): the video began to play, or it ended.
export function liveScreen(pic, changed) {
  const s = { pic, changed };
  screens.push(s); place();
  return {
    want(on) {   // each time the server answers and this screen can be seen
      if (document.hidden) return;
      asked = Date.now();
      if (!on) { trouble = ""; tries = again = 0; end(); } else if (!video && canStream() && asked >= again) start();
    },
    frame: () => (shown || last ? seen : 0),   // when the video frame that is on the screen came; 0 while a still picture is
    still: clearLast,   // a newer still picture has come
    close() { screens.splice(screens.indexOf(s), 1); place(); screens.at(-1)?.changed(); },   // the screen under it is seen again
  };
}
