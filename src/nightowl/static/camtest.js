import { api, make } from "./api.js";
import { field } from "./fold.js";
import { savedView } from "./camview.js";
import { button, row } from "./camsetup.js";

// Movement tuning: sensitivity, which part of the picture counts, and a live test that shows what NightOwl sees.
const GAPS = [[5, "5 seconds"], [15, "15 seconds"], [30, "30 seconds"], [60, "1 minute (default)"], [120, "2 minutes"]];
const LEVELS = ["Lowest", "Low", "Middle (default)", "High", "Highest"];

function testPanel() {
  const box = make("div", ""), bars = make("div", "mt-bars"), note = make("p", "sub", "Starting..."), line = make("div", "mt-line");
  let timer = null;
  bars.append(line);
  const stop = () => { clearInterval(timer); timer = null; };
  const poll = () => {
    if (!box.isConnected) return stop();
    api("/api/camera/motiontest").then((d) => {
      const [m, s] = d.limits, scores = d.scores.slice(-40);
      bars.replaceChildren(line, ...scores.map(([, mean, share, hit]) => { const b = make("i", hit ? "hit" : "", ""); b.style.height = `${Math.min(100, Math.max(mean / m, share / s) * 50)}%`; b.title = `average change ${mean}, changed area ${share}%`; return b; }));
      const hits = scores.filter((x) => x[3]).length;
      note.textContent = !d.ffmpeg ? "This install has no ffmpeg, so pictures cannot be compared."
        : `${d.source === "camera" ? "Movement notes come from the camera's own events; this test compares pictures on the side. " : ""}Each bar is one comparison, newest on the right. Bars above the line count as movement (${hits} of the last ${scores.length}). `
          + (d.events.length ? `The camera's own events arrived ${d.events.length} time${d.events.length === 1 ? "" : "s"} recently.` : d.source === "camera" ? "The camera's own events: none recently." : "");
    }).catch(() => { note.textContent = "Could not reach NightOwl."; });
  };
  poll(); timer = setInterval(poll, 2000);
  box.append(make("p", "sub", "Wave a hand, or watch while the baby moves. Pictures are checked every 2 seconds while this is open."), bars, note);
  return box;
}

export function movementTuning(d, set) {
  const sel = make("select", "");
  LEVELS.forEach((l, i) => sel.append(new Option(l, i + 1)));
  sel.value = d.sens; sel.onchange = () => set({ sens: Number(sel.value) });
  const gap = make("select", "");
  GAPS.forEach(([n, l]) => gap.append(new Option(l, n)));
  gap.value = d.gap; gap.onchange = () => set({ gap: Number(gap.value) });
  const view = savedView(), zoomed = view.z > 1.05;
  const area = d.area ? `Only the zoomed-in part of the picture counts (${d.area.split(",")[0]}x).` : "The whole picture counts.";
  const test = make("div", "");
  const open = button("Open the movement test", () => { test.replaceChildren(testPanel()); open.hidden = true; });
  return [field("Movement sensitivity", sel), make("p", "sub", "Higher notices smaller movement but also more false alarms, such as the light changing."),
    field("Movement notes: at most one every", gap), make("p", "sub", "Shorter shows movement sooner and more often on the night chart, which can fill with dots. Loud-sound notes stay at one a minute."), make("p", "sub", area),
    row(button("Count only the part I have zoomed in on", () => set({ area: `${view.z},${view.x},${view.y}` }), "chip"), button("Count the whole picture", () => set({ area: "" }))),
    ...(zoomed ? [] : [make("p", "sub", "Zoom in on the crib on the Live page first (on this device); that zoom is what gets used.")]), open, test];
}
