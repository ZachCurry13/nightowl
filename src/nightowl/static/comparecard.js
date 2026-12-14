import { api, make } from "./api.js";
import { field, fold, saveOnChange, toast } from "./fold.js";

const WORDS = { inside: "inside the usual range", below: "below the usual range", above: "above the usual range" };

// Device page: the switch, the birthdate, and (when the server has a local AI set up) the AI switch.
export function compareSettingsCard(s, reload) {
  const card = make("div", "card");
  card.append(make("h2", "", "Compare to typical for his age"),
    make("p", "sub", "A rough guide, not medical advice. Off by default. Compares last night's sleeping heart rate and oxygen with published usual ranges for his age. A rough guide, not medical advice. The birthdate stays on this server only."));
  const on = make("input"); on.type = "checkbox"; on.checked = s.on;
  const date = make("input"); date.type = "date"; date.value = s.birthdate; date.setAttribute("aria-label", "Birthdate");
  const ai = make("input"); ai.type = "checkbox"; ai.checked = s.ai; ai.disabled = !s.ai_available;
  const msg = make("p", "sub"), save = make("button", "primary", "Save");
  const l1 = make("label", "check"), l2 = make("label", "check");
  l1.append(on, " Show the comparison");
  l2.append(ai, s.ai_available ? " Add a plain-words explanation from the AI on your own network (only numbers are sent, never his birthdate)" : " Plain-words AI explanation (not set up; see the README)");
  save.onclick = async () => {
    try { await api("/api/compare/settings", { on: on.checked, birthdate: date.value, ai: ai.checked }); toast("Saved"); reload(); }
    catch (e) { msg.textContent = e.message; }
  };
  saveOnChange(save, on, date, ai);
  card.append(l1, field("Birthdate", date), l2, save, msg);
  return fold(card, s.on ? "On" : "Off");
}

// Night page: null when the option is off.
export async function compareNightCard(date, aiOn) {
  const r = await api("/api/compare" + (date ? `?date=${date}` : ""));
  if (!r.on) return null;
  const c = r.result, card = make("div", "card");
  card.append(make("h2", "", `Compared to typical for ${c.age_months} months`));
  if (!c.enough) { card.append(make("p", "sub", "Not enough sleep recorded that night to compare.")); return card; }
  for (const i of c.items) card.append(make("p", "", `${i.metric}: ${i.value} ${i.unit}, ${WORDS[i.status]} (${i.low} to ${i.high}).`));
  card.append(make("p", "sub", `${c.note} Ranges looked up ${c.table_date}; sources: ${[...new Set(c.items.map((i) => i.source))].join("; ")}.`));
  if (aiOn) {
    const out = make("p", "sub"), b = make("button", "chip", "Explain in plain words");
    b.onclick = async () => { b.disabled = true; out.textContent = "Asking the AI on your network…"; try { out.textContent = (await api("/api/compare/explain" + (date ? `?date=${date}` : ""), {})).text; } catch (e) { out.textContent = e.message; } b.disabled = false; };
    card.append(b, out);
  }
  return card;
}
