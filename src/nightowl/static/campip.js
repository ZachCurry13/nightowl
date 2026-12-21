import { api } from "./api.js";
import { savedView } from "./camview.js";
import { loadFull } from "./camfullprefs.js";
import { heroState } from "./live.js";
import { alertText } from "./bedsideview.js";
import { ago, num } from "./format.js";
import { H, W, paint } from "./pipdraw.js";
import { faceShown, lights } from "./meterlogic.js";
import { watchLevels } from "./metercard.js";

// A small floating window over other apps (picture-in-picture). Phones only float a video, so the picture and a few vitals are drawn on a hidden canvas
// and that is played as the video. The picture refreshes every 5 seconds. Where the browser cannot do it, the button is not shown.
export const pipSupported = () => !!(document.pictureInPictureEnabled && HTMLCanvasElement.prototype.captureStream && HTMLVideoElement.prototype.requestPictureInPicture);
const clock = (t) => new Date(t).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
const NAMES = { motion: "movement", sound: "loud sound", cry: "crying", pose: "position" };
const CRY_SHOW_S = 120;

export function pipInfo(status, cam, items, now = Date.now(), level = null, colors = []) {
  const r = status && status.latest, [cls, text, detail] = status ? heroState(status) : ["", "", ""], noReading = !r || r.hr == null;
  const alert = items.alert && status && cls !== "note" ? alertText(status) : "";
  const nums = [];
  if (items.hr && !noReading) nums.push(`${num(r.hr)} bpm`);
  if (items.ox && r && r.ox != null) nums.push(`${num(r.ox)} %`);
  const right = [alert && alert === text ? detail : text];
  if (status && status.latest_age != null) right.push(`${noReading ? "Last reading" : "Updated"} ${ago(status.latest_age)}`);
  const last = cam ? Object.entries(cam.last).filter(([, x]) => x) : [];
  const cry = cam && cam.last.cry && now / 1000 - cam.last.cry.ts < CRY_SHOW_S;
  const meter = items.meter && level && level.on;
  return { lights: meter ? lights(level.db) : -1, colors, face: !!(items.meter && faceShown(level)), nums, right: right.filter(Boolean).slice(0, 2), alert, cry: !!cry, stale: !r || !(status.latest_age <= 180),
    bottom: [...last.map(([k, x]) => `${NAMES[k]} ${clock(x.ts * 1000)}${k === "pose" ? `: ${x.value}` : ""}`), clock(now)].join(" · ") };
}

export async function openPip() {
  const canvas = document.createElement("canvas"), video = document.createElement("video"), ctx = canvas.getContext("2d"), img = new Image(), view = savedView();
  canvas.width = W; canvas.height = H;
  let status = null, cam = null, timers = [], loaded = false, level = null, stopLevels = () => {};
  const css = (n) => getComputedStyle(document.documentElement).getPropertyValue(n).trim() || "#fff", colors = ["--meter-low", "--meter-low", "--meter-mid", "--meter-mid", "--meter-high"].map(css);
  const draw = () => paint(ctx, loaded ? img : null, view, pipInfo(status, cam, loadFull().items, Date.now(), level, colors));
  img.onload = () => { loaded = true; draw(); };
  const picture = () => { img.src = `/api/camera/picture?t=${Date.now()}`; };
  const refresh = () => Promise.all([api("/api/status").then((s) => { status = s; }), api("/api/camera").then((c) => { cam = c; })]).catch(() => {});
  draw();
  video.muted = true; video.playsInline = true; video.srcObject = canvas.captureStream(5);
  await video.play();
  await video.requestPictureInPicture();   // must follow the tap that called this
  picture(); refresh(); stopLevels = watchLevels((l) => { level = l; });
  timers = [setInterval(picture, 5000), setInterval(refresh, 15000), setInterval(draw, 1000)];   // drawing every second keeps the video moving and the "ago" counting
  video.addEventListener("leavepictureinpicture", () => { timers.forEach(clearInterval); stopLevels(); video.srcObject?.getTracks().forEach((t) => t.stop()); }, { once: true });
}
