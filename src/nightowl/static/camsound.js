import { make } from "./api.js";
import { toast } from "./fold.js";

// Live sound: a few seconds behind, up to 30 minutes at a time. It stops when stop() is called (the screen redraws) or the page closes.
export function soundControl() {
  let audio = null;
  const btn = make("button", "chip", "Listen");
  function stop() {
    if (audio) { audio.onerror = audio.onended = null; audio.pause(); audio.removeAttribute("src"); audio.load(); audio = null; }
    btn.textContent = "Listen";
  }
  btn.onclick = () => {
    if (audio) return stop();
    audio = new Audio(`/api/camera/sound?t=${Date.now()}`);
    audio.onerror = audio.onended = () => { toast("No sound from the camera right now"); stop(); };
    audio.play().catch(() => { toast("The browser would not play the sound"); stop(); });
    btn.textContent = "Stop listening";
  };
  addEventListener("pagehide", stop);
  return { button: btn, stop };
}
