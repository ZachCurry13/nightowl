import { pictureState } from "./camstate.js";
import { viaHome } from "./home.js";

// The picture on one screen, and how old it really is. A picture still on its way is not asked for again, so a slow connection gets there in the end.
export function cameraFeed(img) {
  const f = { cam: null, at: 0, loaded: 0, since: Date.now() };
  let asked = 0, blob = null;
  const free = () => { if (blob) URL.revokeObjectURL(blob); blob = null; };
  img.addEventListener("load", () => { f.loaded = Date.now(); asked = 0; free(); });
  img.addEventListener("error", () => { asked = 0; });
  return {
    next(cam) {   // cam: the server's newest answer about the camera
      f.cam = cam; f.at = Date.now();
      if (cam.reason || (asked && f.at - asked < 15000)) return;
      const t = asked = f.at;
      viaHome("/api/camera/picture").then(async (r) => {
        if (asked !== t) return;
        if (!r) { img.src = `/api/camera/picture?t=${t}`; return; }
        if (!r.ok) { asked = 0; return; }   // the server has no picture right now
        free(); img.src = blob = URL.createObjectURL(await r.blob());
      });
    },
    state: () => pictureState(f),
    get cam() { return f.cam; },
  };
}
