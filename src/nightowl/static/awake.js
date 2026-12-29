// Keeps the screen on while something is open. A browser has a switch for that only on https (or this computer's own address). On a plain http address, which is what most people use at
// home, a playing video keeps the screen on just the same, so a black one is played behind everything else. It has to cover a good part of the screen to count, but it cannot be seen.
export function stayAwake(host) {
  let lock = null, film = null, on = true;

  function playFilm() {
    if (film) return void film.video.play().catch(() => {});
    if (!HTMLCanvasElement.prototype.captureStream) return;
    const canvas = document.createElement("canvas"), g = canvas.getContext("2d"), video = document.createElement("video");
    let n = 0;
    const paint = () => { g.fillStyle = n++ % 2 ? "#000000" : "#010101"; g.fillRect(0, 0, 16, 16); };   // a picture that never changes would not count as playing
    canvas.width = canvas.height = 16; paint();
    Object.assign(video, { muted: true, playsInline: true, className: "awake", srcObject: canvas.captureStream(2) });
    video.setAttribute("aria-hidden", "true");
    host.prepend(video);
    film = { video, timer: setInterval(paint, 1000) };
    video.play().catch(() => {});   // muted, so it is allowed without a tap
  }

  async function hold() {
    if (!on || lock || document.hidden) return;
    try {
      const got = await navigator.wakeLock.request("screen");   // missing on http, and refused in battery saver: both end up in the catch
      if (!on) return void got.release().catch(() => {});
      lock = got;
      got.addEventListener?.("release", () => { lock = null; });
    } catch { if (on) playFilm(); }
  }

  document.addEventListener("visibilitychange", hold);   // the phone lets go when another app is used: ask again on the way back
  hold();
  return () => {
    on = false;
    document.removeEventListener("visibilitychange", hold);
    lock?.release().catch(() => {}); lock = null;
    if (film) { clearInterval(film.timer); film.video.srcObject.getTracks().forEach((t) => t.stop()); film.video.remove(); film = null; }
  };
}
