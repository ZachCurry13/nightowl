import { api, make } from "./api.js";
import { dayLabel } from "./format.js";

const TAGS = ["teething", "sick", "vaccine", "travel", "growth spurt", "new routine", "hot room", "late nap"];

// Night page: tags and a note for this night.
export async function notesCard(date) {
  const saved = (await api(`/api/notes?from=${date}&to=${date}`))[date] || { tags: [], note: "" };
  const card = make("div", "card"), chips = make("div", "chips"), on = new Set(saved.tags);
  card.append(make("h2", "", "Notes for this night"));
  for (const t of TAGS) {
    const c = make("button", "chip" + (on.has(t) ? " on" : ""), t);
    c.onclick = () => { on.has(t) ? on.delete(t) : on.add(t); c.classList.toggle("on", on.has(t)); };
    chips.append(c);
  }
  const note = make("textarea"); note.rows = 2; note.maxLength = 500; note.value = saved.note; note.placeholder = "Anything that explains the night (optional)"; note.setAttribute("aria-label", "Note for this night");
  const msg = make("p", "sub"), save = make("button", "primary", "Save");
  save.onclick = async () => { try { await api("/api/notes", { date, tags: [...on], note: note.value }); msg.textContent = "Saved."; } catch (e) { msg.textContent = e.message; } };
  card.append(chips, note, save, msg);
  return card;
}

// Trends page: the tagged nights in the chosen range.
export async function trendNotesCard(rows) {
  if (!rows.length) return null;
  const notes = await api(`/api/notes?from=${rows[0].date}&to=${rows.at(-1).date}`), days = Object.keys(notes);
  if (!days.length) return null;
  const card = make("div", "card");
  card.append(make("h2", "", "Tagged nights"));
  for (const d of days.reverse()) card.append(make("p", "", `${dayLabel(d)}: ${notes[d].tags.join(", ")}${notes[d].note ? (notes[d].tags.length ? " · " : "") + notes[d].note : ""}`));
  return card;
}
