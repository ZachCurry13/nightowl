import { api, make } from "./api.js";
import { button, fail } from "./camsetup.js";

const note = (t) => make("p", "sub", t), gb = (n) => (n / 2 ** 30).toFixed(1);

// Settings, Camera, Position check: the models that can read pictures. One that is on your own AI server can be used, others can be installed there.
// d: the camera as the server describes it; set(o) saves a camera setting and draws Settings again.
export function modelList(d, set) {
  const box = make("div", "");
  let timer = null;

  async function install(m, works) {
    if (!confirm(`Download ${m.label}? It is about ${m.size_gb} GB, and your AI server downloads it.`)) return;
    try {
      await api("/api/ai/install", { model: m.name, confirm: true });
      if (!works) await api("/api/camera/settings", { ai_model: m.name });   // the chosen one is not there, so this is the one to use
    } catch (e) { fail(e); }
    draw();
  }

  async function draw() {
    clearTimeout(timer);
    const s = await api("/api/camera/models"), p = s.pull, busy = !!p.model && !p.done;
    if (!s.server) return box.replaceChildren(note("First choose an AI server on your own network: Settings, Insights, AI setup."));
    if (!s.reachable) return box.replaceChildren(note("Your AI server does not answer right now."), button("Try again", () => draw().catch(fail)));
    const rows = s.models.map((m) => {
      const r = make("div", "test-row"), text = make("div", "grow"), mine = m.name === s.model;
      text.append(make("b", "", m.label), make("div", "sub", `${m.size_gb} GB${m.installed ? " · already on your AI server" : ""}`));
      r.append(text, m.installed && mine ? make("span", "in-use", d.ai ? "✓ In use" : "✓ Chosen") : m.installed ? button("Use", () => set({ ai_model: m.name })) : Object.assign(button("Install", () => install(m, s.works), "chip on"), { disabled: busy }));
      return r;
    });
    if (d.ai && !s.works && !busy) rows.unshift(make("p", "warn-text", `The check cannot work: the chosen model (${s.models.find((m) => m.name === s.model)?.label || s.model}) is not on your AI server. Install it, or use another one.`));
    if (p.model && (busy || p.error)) rows.push(note(p.error ? `Download of ${p.model} failed: ${p.error}` : `Downloading ${p.model}: ${p.status}${p.total ? `, ${gb(p.completed)} of ${gb(p.total)} GB` : ""}`));
    if (busy) {
      rows.push(Object.assign(make("progress", ""), { max: p.total || 1, value: p.completed || 0 }));
      timer = setTimeout(() => box.isConnected && draw().catch(() => {}), 2000);
    }
    box.replaceChildren(...rows, note(`Not measured: which one is best on a crib at night. Install one or two and compare them below. To be quick, a model needs its size plus about 1.5 GB of free graphics memory. This list is from ${s.date}.`));
  }
  draw().catch(() => {});
  return box;
}
