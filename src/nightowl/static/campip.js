import { api, clockTime } from "./api.js";
import { savedView } from "./camview.js";
import { loadFull } from "./camfullprefs.js";
import { cameraFeed } from "./camfeed.js";
import { camNotes, vitals } from "./camstate.js";
import { faceShown, lights } from "./meterlogic.js";
import { levelAsker } from "./metercard.js";
import { H, W, paint } from "./pipdraw.js";

// A small floating window over other apps (picture-in-picture). Phones only float a video, so the picture and a few vitals are drawn on a hidden canvas
// and that is played as the video. The picture refreshes every 5 seconds. Where the browser cannot do it, the button is not shown.
export const pipSupported = () => !!(document.pictureInPictureEnabled && HTMLCanvasElement.prototype.captureStream && HTMLVideoElement.prototype.requestPictureInPicture);
const CRY_SHOW_S = 120;

// What to draw, following the same choices as Full screen (Settings, Camera, Full screen view).
export function pipInfo({ cam, picture, status, statusAt, level, items, colors }, now = Date.now()) {
  const { nums, right, alert, stale } = vitals(status, statusAt, items, now), meter = items.meter && level && level.on && level.db != null;
  return { nums: nums.map((n) => n.join(" ")), right: right.slice(0, 2), alert, stale, old: picture.text, colors, lights: meter ? lights(level.db) : -1, face: !!items.meter && faceShown(level),
    cry: !!(cam && cam.last.cry && now / 1000 - cam.last.cry.ts < CRY_SHOW_S),
    bottom: [...(items.camera ? camNotes(cam, clockTime) : []), ...(items.clock ? [clockTime(now / 1000)] : [])].join(" · ") };
}

function everySecond(fn) {
  let t = null, w = null;
  const plain = () => { w = null; t = t || setInterval(fn, 1000); };
  try { w = new Worker(new URL("./ticker.js", import.meta.url)); w.onmessage = fn; w.onerror = plain; } catch { plain(); }
  return () => { w?.terminate(); clearInterval(t); };
}

export async function openPip() {
  const canvas = document.createElement("canvas"), video = document.createElement("video"), ctx = canvas.getContext("2d"), img = new Image(), view = savedView(), feed = cameraFeed(img);
  canvas.width = W; canvas.height = H;
  const css = getComputedStyle(document.documentElement), colors = ["--meter-low", "--meter-low", "--meter-mid", "--meter-mid", "--meter-high"].map((n) => css.getPropertyValue(n).trim() || "#fff");
  let status = null, statusAt = 0, level = null, n = 0;
  const draw = () => paint(ctx, img, view, pipInfo({ cam: feed.cam, picture: feed.state(), status, statusAt, level, items: loadFull().items, colors }));
  const look = () => api("/api/camera", undefined, 8000).then(feed.next).catch(() => {});
  const read = () => api("/api/status", undefined, 15000).then((s) => { status = s; statusAt = Date.now(); }).catch(() => {});
  const ask = levelAsker((l) => { level = l; });
  const tick = () => {   // drawing every second keeps the video moving and the ages counting
    if (n % 5 === 0) look();
    if (n % 15 === 0) read();
    if (!feed.cam || feed.cam.meter) ask();
    n++; draw();
  };
  draw();
  video.muted = true; video.playsInline = true; video.srcObject = canvas.captureStream(5);
  const end = () => video.srcObject.getTracks().forEach((t) => t.stop());
  try { await video.play(); await video.requestPictureInPicture(); }   // must follow the tap that called this
  catch (e) { end(); throw e; }
  tick();
  const stop = everySecond(tick);
  video.addEventListener("leavepictureinpicture", () => { stop(); end(); }, { once: true });
}
