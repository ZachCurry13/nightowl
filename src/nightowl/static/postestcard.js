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
    out.append(say(`Last test: ${a.foot} foot, ${a.hold} s per step. First ${15} s of each step is ignored while he is moved.`));
    const tbl = make("table", ""), head = make("tr", "");
    for (const h of ["Step", "Readings", "Codes (count)", "Code changed after"]) head.append(make("th", "", h));
    tbl.append(head);
    for (const s of a.steps) {
      const tr = make("tr", ""), codes = Object.entries(s.codes).map(([c, n]) => `${c}×${n}`).join(", ") || "none";
      tr.append(make("td", "", s.name), make("td", "", String(s.readings)), make("td", "", codes + (s.clear ? " (clear)" : "")), make("td", "", s.code_changed_after_s == null ? "no change" : `${s.code_changed_after_s} s`));
      tbl.append(tr);
    }
    out.append(tbl);
    const shared = Object.entries(a.codes_shared_by_steps);
    out.append(say(shared.length ? shared.map(([c, n]) => `Code ${c} was the clear code in: ${n.join(", ")}.`).join(" ") : "No code was clear in more than one step yet."));
    out.append(say("This does not label anything. Ask Claude to compare it with the field changes, or label a code on the position card once it is clear."));
    return out;
  }

  function draw(d) {
    clearTimeout(timer); skew = d.now - Date.now() / 1000;
    const run = d.run && !d.run.ended && d.active ? d.run : null, kids = [];
    if (!run) {
      kids.push(say("Run this when he is awake and someone is holding him. NightOwl polls as fast as allowed and you move him through six positions, tapping Ready each time."));
      const foot = make("select", ""), hold = make("select", "");
      for (const f of ["left", "right"]) foot.append(new Option(`Sock on his ${f} foot`, f, false, f === d.default_foot));
      for (const h of d.holds) hold.append(new Option(`${h} seconds per step`, h, false, h === 90));
      const go = make("button", "primary", "Start test"); go.onclick = () => post({ action: "start", foot: foot.value, hold: Number(hold.value) });
      kids.push(foot, hold, go);
      const r = results(d.analysis); if (r) kids.push(r);
    } else {
      const done = run.steps.filter((s) => s.start), i = done.length - 1, left = i < 0 ? 0 : Math.ceil(run.hold - (Date.now() / 1000 + skew - done[i].start));
      const stop = make("button", "chip", "Finish and see results"); stop.onclick = () => post({ action: "finish" });
      if (left > 0) { kids.push(make("b", "", `${run.steps[i].name}: ${left} s`), say("Keep him in this position.")); timer = setTimeout(() => draw(d), 1000); }
      else if (done.length < run.steps.length) {
        const go = make("button", "primary", "Ready"); go.onclick = () => post({ action: "ready" });
        kids.push(make("b", "", `Next: ${run.steps[done.length].name}`), say("Put him in position, then tap Ready."), go);
      } else kids.push(make("b", "", "All steps done"));
      kids.push(stop);
    }
    box.replaceChildren(...kids);
  }
  api("/api/postest").then(draw).catch(() => box.replaceChildren(say("Could not load the position test.")));
  return card;
}
