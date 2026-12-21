import { make } from "./api.js";
import { onTop, toast } from "./fold.js";

// Live sound from the camera, a few seconds behind. There is one player for the whole page, so every Listen button shows the same thing, and it plays on while the screen changes.
// After a hiccup, or at the server's half-hour limit, it starts again by itself. If it cannot, it beeps and stays on screen saying so: silence would sound like a quiet room.
const TRIES = 5, STEADY_MS = 30000, buttons = new Set();
let audio = null, ac = null, timer = null, tries = 0, began = 0, played = false, bar = null;

const paint = () => buttons.forEach((b) => { b.textContent = audio ? "Stop listening" : "Listen"; b.classList.toggle("on", !!audio); });

function beep() {
  if (!ac) return;
  for (const at of [0, 0.4, 0.8]) {
    const o = ac.createOscillator(), g = ac.createGain();
    o.frequency.value = 880; o.connect(g); g.connect(ac.destination);
    g.gain.setValueAtTime(0.25, ac.currentTime + at); g.gain.exponentialRampToValueAtTime(0.001, ac.currentTime + at + 0.3);
    o.start(ac.currentTime + at); o.stop(ac.currentTime + at + 0.32);
  }
}

function play() {
  began = Date.now();
  audio.src = `/api/camera/sound?t=${began}`;
  audio.play().catch((e) => { if (e.name === "NotAllowedError") { stopSound(); toast("The browser would not play the sound"); } });   // anything else also arrives as an error event
}

function dropped() {
  if (!audio) return;
  if (Date.now() - began > STEADY_MS) tries = 0;   // it had been playing well, so this is a new problem
  if (++tries <= (played ? TRIES : 1)) { clearTimeout(timer); timer = setTimeout(play, tries === 1 ? 500 : 3000); return; }
  const was = played;
  stopSound();
  if (!was) return toast("No sound from the camera right now");
  beep();
  bar = make("div", "update-bar"); bar.setAttribute("role", "alert");
  const again = make("button", "primary", "Listen again"), ok = make("button", "chip", "OK");
  again.onclick = start; ok.onclick = () => bar.remove();
  bar.append(make("span", "", `The camera's sound stopped at ${new Date().toLocaleTimeString([], { hour: "numeric", minute: "2-digit" })}. You are not listening any more.`), again, ok);
  onTop().append(bar);
}

function start() {
  bar?.remove(); bar = null;
  try { ac = ac || new AudioContext(); ac.resume(); } catch { ac = null; }   // only a tap may switch this on, so it is made ready now
  audio = new Audio(); tries = 0; played = false;
  audio.onended = audio.onerror = dropped; audio.onplaying = () => { played = true; };
  play(); paint();
}

export function stopSound() {
  clearTimeout(timer);
  const a = audio; audio = null;
  if (a) { a.onended = a.onerror = a.onplaying = null; a.pause(); a.removeAttribute("src"); a.load(); }
  paint();
}

export function soundButton() {
  const b = make("button", "chip");
  b.onclick = () => (audio ? stopSound() : start());
  buttons.add(b); paint();
  return b;
}
export const dropButton = (b) => buttons.delete(b);
addEventListener("pagehide", stopSound);
