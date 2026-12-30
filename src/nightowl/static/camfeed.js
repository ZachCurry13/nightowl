import { OLD_S, pictureState } from "./camstate.js";
import { isLive, liveScreen } from "./camlive.js";
import { viaHome } from "./home.js";

// The picture on one screen, and how old it really is. A picture still on its way is not asked for again, so a slow connection gets there in the end.
// pic: the element around the picture, for a screen that shows live video when it can get it; changed(): that began or ended.
export function cameraFeed(img, pic = null, changed = () => {}) {
  const f = { cam: null, at: 0, loaded: 0, since: Date.now() };
  let asked = 0, blob = null;
  const free = () => { if (blob) URL.revokeObjectURL(blob); blob = null; };
  const still = () => {
    const now = Date.now();
    if (asked && now - asked < 15000) return;
    asked = now;
    viaHome("/api/camera/picture").then(async (r) => {
      if (asked !== now) return;
      if (!r) { img.src = `/api/camera/picture?t=${now}`; return; }
      if (!r.ok) { asked = 0; return; }   // the server has no picture right now
      free(); img.src = blob = URL.createObjectURL(await r.blob());
    });
  };
  const live = pic && liveScreen(pic, () => { if (!isLive() && !f.cam?.reason && !document.hidden) still(); changed(); });
  img.addEventListener("load", () => { f.loaded = Date.now(); asked = 0; free(); live?.still(); });
  img.addEventListener("error", () => { asked = 0; });
  return {
    next(cam) {   // cam: the server's newest answer about the camera
      f.cam = cam; f.at = Date.now();
      live?.want(!!cam.live && !cam.reason);
      if (!cam.reason && !(live && isLive())) still();
    },
    state() {
      const frame = live ? live.frame() : 0;
      if (!frame) return pictureState(f);
      return (Date.now() - frame) / 1000 <= OLD_S && !f.cam?.reason ? { dim: false, text: "", live: isLive() } : pictureState({ ...f, loaded: frame });
    },
    close: () => live?.close(),
    get cam() { return f.cam; },
  };
}
