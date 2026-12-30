import { api, make } from "./api.js";
import { button, fail, row } from "./camsetup.js";

// The Picture check: the camera's picture right now goes to your own AI server, every model that can read pictures is asked about that same picture, and the answers are shown side by side.
export function pictureCheck(d, toggle, set) {
  const card = make("div", "card"), shot = make("img", "cam-shot"), table = make("table", "cam-cmp"), after = make("p", "sub"), cells = (kind, ...texts) => { const tr = make("tr", ""); tr.append(...texts.map((t) => make(kind, "", t))); return tr; };
  shot.alt = "The picture that was checked"; shot.hidden = true;

  async function ask(m, same) {
    const tr = cells("td", m.label, "Asking...", "", "");
    table.append(tr);
    try {
      const r = await api("/api/camera/picturecheck", { model: m.name, same }), [there, pose, ...more] = r.answers.map(([, a]) => a);
      tr.replaceWith(cells("td", m.label, there, pose, `${r.seconds} s`), ...(more.length ? [extra(r.answers.slice(2).map(([q, a]) => `${q}: ${a}`).join(" · "))] : []));
    } catch (e) { tr.replaceWith(cells("td", m.label), extra(e.message)); }
  }
  const extra = (text) => { const tr = cells("td", text); tr.className = "sub"; tr.firstChild.colSpan = 4; return tr; };

  async function run() {
    go.disabled = true; after.textContent = "";
    try {
      const have = (await api("/api/camera/models")).models.filter((m) => m.installed);
      if (!have.length) throw new Error("Install a model that can read pictures first.");
      table.replaceChildren(cells("th", "Model", "Baby there?", "Position", "Time"));
      for (const [i, m] of have.entries()) {   // one after the other: they share the same graphics card
        await ask(m, i > 0);
        if (!i) { shot.src = `/api/camera/tested?t=${Date.now()}`; shot.hidden = false; }
      }
      after.textContent = "These are guesses from one picture: compare them with what you see. The time includes loading the model.";
    } catch (e) { after.textContent = e.message; fail(e); }
    go.disabled = false;
  }
  const go = button("Check this picture now", run, "chip on");
  card.append(make("h2", "", "Compare on this picture"), make("p", "sub", "Asks every installed model about the picture the camera shows right now. Nothing is saved and nothing leaves your network. Try it in the daytime and at night: the infrared picture is the hardest."),
    shot, table, after, row(go), toggle("Also ask about a covered face and the blanket", d.look_more, "Only used by this test for now: it asks more questions, so it takes longer.", (v) => set({ look_more: v })));
  return card;
}
