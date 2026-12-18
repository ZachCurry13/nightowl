import { api, make } from "./api.js";

// Guided position test: tap Ready for each step, hold him that way until the timer ends. Only shows what the readings did; labels nothing.
export function postestCard() {
  const card = make("div", "card", ""); const box = make("div", ""); card.append(make("h2", "", "Position test"), box);   // the fold wrapper reads the heading and moves box, so draw() only touches box
  let timer = null, skew = 0;
  const say = (t) => make("p", "sub", t);
  const post = (body) => api("/api/postest", body).then(draw).catch((e) => alert(e.message));

  function results(a) {
    if (!a || !a.steps.length) return null;
    const out = make("div", "");
    out.append(say(`Last test: ${a.foot} foot, ${a.hold} s per step. First ${45} s of each step, and any moving readings, are ignored.`));
    const tbl = make("table", ""), head = make("tr", "");
    for (const h of ["Step", "Readings", "Codes (count)", "Code changed after"]) head.append(make("th", "", h));
    tbl.append(head);
    for (const s of a.steps) {
      const tr = make("tr", ""), codes = Object.entries(s.codes).map(([c, n]) => `${c}×${n}`).join(", ") || "none";
      tr.append(make("td", "", s.name), make("td", "", String(s.readings)), make("td", "", codes + (s.clear ? " (clear)" : !s.enough ? " (too few calm readings)" : "")), make("td", "", s.code_changed_after_s == null ? "no change" : `${s.code_changed_after_s} s`));
      tbl.append(tr);
    }
    out.append(tbl);
    const shared = Object.entries(a.codes_shared_by_steps);
    out.append(say(shared.length ? shared.map(([c, n]) => `Code ${c} was the clear code in: ${n.join(", ")}.`).join(" ") : "No code was clear in more than one step yet."));
    const rep = Object.entries(a.repeats || {});
    if (rep.length) out.append(say(rep.map(([name, [x, y]]) => `${name}, twice: ${x === y ? `same code (${x})` : `different codes (${x} then ${y})`}.`).join(" ")));
    out.append(say("This does not label anything. Ask Claude to compare it with the field changes, or label a code on the position card once it is clear."));
    return out;
  }

  let ac = null, lock = null, phase = null;
  const unlock = () => {   // phones only allow sound and a screen lock after a tap, so this runs inside the Start and Ready taps
    try { ac = ac || new AudioContext(); ac.resume(); } catch { ac = null; }
    try { navigator.wakeLock?.request("screen").then((l) => { lock = l; }, () => {}); } catch { /* optional */ }
  };
  const cue = () => {
    navigator.vibrate?.([400, 150, 400]);
    if (!ac) return;
    for (const [i, hz] of [[0, 660], [0.25, 880]]) {
      const o = ac.createOscillator(), g = ac.createGain(); o.frequency.value = hz; o.connect(g); g.connect(ac.destination);
      g.gain.setValueAtTime(0.3, ac.currentTime + i); g.gain.exponentialRampToValueAtTime(0.001, ac.currentTime + i + 0.22);
      o.start(ac.currentTime + i); o.stop(ac.currentTime + i + 0.25);
    }
  };
  const mmss = (s) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;

  function draw(d) {
    skew = d.now - Date.now() / 1000; tick(d);
  }

  function tick(d) {
    clearTimeout(timer);
    const run = d.run && !d.run.ended && d.active ? d.run : null, kids = [];
    if (!run) {
      phase = null; lock?.release?.().catch(() => {}); lock = null;
      kids.push(say("Run this when he is awake and someone is holding him. Tap Start and he is already in the first position. You get a beep, a buzz and a big message when it is time to move him."));
      const foot = make("select", ""), hold = make("select", "");
      for (const f of ["left", "right"]) foot.append(new Option(`Sock on his ${f} foot`, f, false, f === d.default_foot));
      for (const h of d.holds.filter((x) => x >= 120)) hold.append(new Option(`${h >= 120 ? h / 60 + " minutes" : h + " seconds"} per step`, h, false, h === 180));
      const go = make("button", "primary", "Start test: he is in the first position");
      go.onclick = () => { unlock(); api("/api/postest", { action: "start", foot: foot.value, hold: Number(hold.value) }).then(() => post({ action: "ready" })).catch((e) => alert(e.message)); };
      kids.push(foot, hold, go);
      const r = results(d.analysis); if (r) kids.push(r);
    } else {
      const done = run.steps.filter((s) => s.start), i = done.length - 1, n = run.steps.length;
      const left = i < 0 ? 0 : Math.ceil(run.hold - (Date.now() / 1000 + skew - done[i].start));
      const stop = make("button", "chip", "Finish and see results"); stop.onclick = () => post({ action: "finish" });
      const next = left > 0 ? "hold" : done.length < n ? "ready" : "done";
      if (phase && phase !== next && next !== "hold") cue();
      phase = next;
      if (next === "hold") {
        const bar = make("div", "ptbar"); bar.append(make("i", "")); bar.firstChild.style.width = `${100 * (1 - left / run.hold)}%`;
        kids.push(make("p", "sub", `Step ${i + 1} of ${n}`), make("h3", "", run.steps[i].name), make("div", "ptclock", mmss(left)), bar, say("Keep him in this position. You will hear a beep and feel a buzz when the time is up."));
        timer = setTimeout(() => tick(d), 1000);
      } else if (next === "ready") {
        const go = make("button", "primary ptgo", "Ready: he is in position"); go.onclick = () => { unlock(); post({ action: "ready" }); };
        kids.push(make("p", "sub", `Step ${done.length + 1} of ${n}`), make("h3", "", `Move him now: ${run.steps[done.length].name}`), say("Put him in position, then tap Ready. The timer starts when you tap."), go);
        timer = setTimeout(() => { cue(); tick(d); }, 15000);   // keeps nudging until you tap
      } else kids.push(make("h3", "", "All steps done"), say("Tap Finish to see what the readings did."));
      kids.push(stop);
    }
    box.replaceChildren(...kids);
  }
  api("/api/postest").then(draw).catch(() => box.replaceChildren(say("Could not load the position test.")));
  return card;
}
