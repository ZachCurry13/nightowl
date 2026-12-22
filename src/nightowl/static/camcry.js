import { api, make } from "./api.js";
import { field } from "./fold.js";
import { button, fail, row } from "./camsetup.js";

// Settings, Camera: crying detection. A small sound model on the NightOwl computer scores the camera's sound; nothing is recorded or sent anywhere.
export function cryCard(d, toggle, set, plain, canNotify) {
  const help = (t) => make("p", "sub", t), out = make("p", "sub", "");
  if (!d.cry_ok) return plain("Crying detection", help("Not available in this install: the sound model or its packages are missing."));
  const thr = make("input", ""), test = button("Listen now and score it", () => {
    test.disabled = true; out.textContent = "Listening for 3 seconds...";
    api("/api/camera/crytest", {}).then((r) => { out.textContent = `Crying score ${r.score} % (a note is made at ${r.threshold} % or more). Loudest moment ${r.loud} dB${r.loud >= r.need ? ", loud enough to recognize crying." : `. Fine for a quiet room, but crying should read above ${r.need} dB. If it does not, move the camera closer or turn its microphone up, because soft crying is often missed.`}`; })
      .catch((e) => { out.textContent = e.message || "The test did not work."; fail(e); }).finally(() => { test.disabled = false; });
  }, "chip on");
  thr.type = "number"; thr.min = 10; thr.max = 95; thr.step = 5; thr.value = d.cry_thr; thr.setAttribute("aria-label", "Crying limit in percent");
  thr.onchange = () => set({ cry_thr: Number(thr.value) });
  const last = d.cry_last ? `Last listen: score ${Math.round(d.cry_last[1] * 100)} %, ${Math.round(Date.now() / 1000 - d.cry_last[0])} s ago.` : "";
  return plain("Crying detection",
    toggle("Listen for crying", d.cry, "Listens for 3 seconds about every 20 seconds and puts a red dot on the night chart when it sounds like a baby crying. The sound is scored on this computer and thrown away. It is a guess: it will miss some crying and flag some noises, and it never replaces the Owlet app or listening yourself.", (v) => set({ cry: v })),
    toggle("Send a phone notification", d.cry_push, "After two listens in a row sound like crying; at most one every 10 minutes. The message says only that crying was heard.", (v) => set({ cry_push: v })),
    ...(d.cry_push && !canNotify ? [make("p", "sub warn-text", "No phone is set up for notifications yet, so nothing will arrive. Turn it on in Settings, Alerts, Phone notifications.")] : []),
    field("Crying limit (percent)", thr), help("30 is a good start, measured on recordings of crying babies in a camera's sound quality: about 9 in 10 three-second listens with crying were caught, and 7 in 10 from far away. Cats, creaking doors and laughing set it off now and then. A nursery sound playing near the camera hides crying: in a test that mixed the two, a noise-like one (white noise, pink noise, rain, a fan) as loud as the crying at the camera hid nearly all of it, and one 10 dB softer hid about a third to a half. A lower limit catches more and is wrong more often. None of this was measured with your own camera, so press the test once while it is quiet and once during crying."),
    row(test), out, last ? help(last) : make("span"));
}
