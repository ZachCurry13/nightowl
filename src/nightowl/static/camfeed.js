import { pictureState } from "./camstate.js";

// The picture on one screen, and how old it really is. A picture still on its way is not asked for again, so a slow connection gets there in the end.
export function cameraFeed(img) {
  const f = { cam: null, at: 0, loaded: 0, since: Date.now() };
  let asked = 0;
  img.addEventListener("load", () => { f.loaded = Date.now(); asked = 0; });
  img.addEventListener("error", () => { asked = 0; });
  return {
    next(cam) {   // cam: the server's newest answer about the camera
      f.cam = cam; f.at = Date.now();
      if (cam.reason || (asked && f.at - asked < 15000)) return;
      asked = f.at; img.src = `/api/camera/picture?t=${asked}`;
    },
    state: () => pictureState(f),
    get cam() { return f.cam; },
  };
}
