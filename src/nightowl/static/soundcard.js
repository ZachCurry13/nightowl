import { api, make } from "./api.js";
import { field, fold, saveOnChange, toast } from "./fold.js";

let audio = null, timer = null;   // one preview at a time, for the whole page
const stopPreview = () => { clearTimeout(timer); if (audio) { audio.pause(); audio.removeAttribute("src"); audio = null; } };

const num = (v, step) => { const i = make("input"); i.type = "number"; i.value = v; i.inputMode = "numeric"; if (step) i.step = step; return i; };
const text = (v, ph) => { const i = make("input"); i.value = v; i.placeholder = ph; i.autocomplete = "off"; i.spellcheck = false; return i; };
const check = (label, on) => { const i = make("input"); i.type = "checkbox"; i.checked = on; const l = make("label", "check"); l.append(label, i); return [l, i]; };

// Settings, Sound: three cards. Each one saves only its own fields.
export function soundCards(s, reload) {
  stopPreview();   // the page was drawn again (a save, or a change of section): never leave an old preview playing
  const post = (body, msg) => async () => { try { await api("/api/sound", body()); toast("Saved"); reload(); } catch (e) { msg.textContent = e.message; } };

  // 1. Switch and addresses
  const a = make("div", "card"), am = make("p", "sub");
  a.append(make("h2", "", "Nursery sound"), make("p", "sub", "Plays a calm sound on a Cast speaker (Google Home, Nest) after he has been asleep with good readings for a while. Keep the speaker away from the crib and the volume low. Never a replacement for the Owlet app's alarms."));
  const [onL, on] = check("Play the sound automatically", s.on === "1");
  const spk = text(s.speaker, "Speaker address, like 192.168.1.20"), base = text(s.base, "http://192.168.1.10:8080");
  const saveA = make("button", "primary", "Save"), test = make("button", "chip", "Test the speaker"), stop = make("button", "chip", "Stop the sound");
  saveOnChange(saveA, on, spk, base);
  saveA.onclick = post(() => ({ on: on.checked, speaker: spk.value, base: base.value }), am);
  test.onclick = async () => { am.textContent = "Connecting to the speaker…"; try { await api("/api/sound/test", {}); for (let i = 0; i < 20; i++) { await new Promise((r) => setTimeout(r, 2000)); const t = await api("/api/sound"); if (t.error) { am.textContent = t.error; return; } if (t.playing) { am.textContent = "Playing for 10 seconds."; return; } } am.textContent = "No answer from the speaker yet. Check the addresses."; } catch (e) { am.textContent = e.message; } };
  stop.onclick = async () => { try { await api("/api/sound/stop", {}); am.textContent = "Stopped."; } catch (e) { am.textContent = e.message; } };
  const row = make("div", "chips"); row.append(saveA, test, stop);
  if (s.error) am.textContent = `Last problem: ${s.error}`;
  a.append(onL, field("Speaker address", spk), field("Address the speaker uses to reach NightOwl", base), row, am);

  // 2. Which sound
  const b = make("div", "card"), bm = make("p", "sub");
  b.append(make("h2", "", "Which sound"), make("p", "sub", "Rain and ocean are made by the app and sound like filtered noise, not recordings. Your own file can be wav, mp3, ogg or m4a, up to 25 MB."));
  let pick = s.name;
  const picks = make("div", "chips"), saveB = make("button", "primary", "Save"), prev = make("button", "chip", "Preview here");
  saveB.disabled = true;
  const names = { ...s.sounds, ...(s.custom ? { custom: "Your file" } : {}) };
  for (const [key, label] of Object.entries(names)) {
    const c = make("button", "chip" + (key === pick ? " on" : ""), label);
    c.onclick = () => { pick = key; saveB.disabled = false; picks.querySelectorAll(".chip").forEach((x) => x.classList.toggle("on", x === c)); if (audio) play(); };   // a preview that is playing switches to the new sound
    picks.append(c);
  }
  const play = () => {
    stopPreview();
    audio = new Audio(`/api/sound/file/${pick}.${pick === "custom" ? s.custom_ext || "wav" : "wav"}`); audio.volume = 0.5;
    audio.onerror = () => { stopPreview(); prev.textContent = "Preview here"; bm.textContent = "The preview would not play."; };
    audio.play().catch(() => {}); prev.textContent = "Stop preview"; bm.textContent = "";
    timer = setTimeout(() => { stopPreview(); prev.textContent = "Preview here"; }, 30000);   // a preview ends by itself after 30 seconds
  };
  prev.onclick = () => { if (audio) { stopPreview(); prev.textContent = "Preview here"; } else play(); };
  saveB.onclick = post(() => ({ name: pick }), bm);
  const file = make("input"); file.type = "file"; file.accept = ".wav,.mp3,.ogg,.m4a"; file.setAttribute("aria-label", "Your own sound file");
  const up = make("button", "chip", "Use my own file");
  up.onclick = async () => {
    const f = file.files[0], ext = f && f.name.split(".").pop().toLowerCase();
    if (!f) { bm.textContent = "Choose a file first."; return; }
    const r = await fetch(`/api/sound/upload?ext=${encodeURIComponent(ext)}`, { method: "POST", headers: { "X-NightOwl": "1" }, body: f });
    if (r.ok) { toast("File saved"); reload(); } else bm.textContent = await r.text();
  };
  const r2 = make("div", "chips"); r2.append(saveB, prev);
  b.append(picks, r2, file, up, bm);

  // 3. Volume and timing
  const c = make("div", "card"), cm = make("p", "sub");
  c.append(make("h2", "", "Volume and timing"), make("p", "sub", "The volume cap is set on the speaker each time the sound starts and is never raised. Check it once with a sound-meter app held at the crib; aim under about 50 dB."));
  const vol = num(s.volume), mins = num(s.minutes), after = num(s.stop_after), [wakeL, wake] = check("Stop when he wakes up", s.stop_wake === "1");
  const saveC = make("button", "primary", "Save"); saveOnChange(saveC, vol, mins, after, wake);
  saveC.onclick = post(() => ({ volume: +vol.value, minutes: +mins.value, stop_after: +after.value, stop_wake: wake.checked }), cm);
  const two = make("div", "two"); two.append(field("Volume cap (%)", vol), field("Asleep for (min) before it starts", mins));
  c.append(two, field("Stop after (min)", after), wakeL, saveC, cm);

  return [fold(a, `${s.on === "1" ? "On" : "Off"}${s.playing ? " · playing now" : ""} · starts after ${s.minutes} min asleep`), fold(b, names[s.name] || s.name), fold(c, `Cap ${s.volume}% · stop after ${s.stop_after} min`)];
}
