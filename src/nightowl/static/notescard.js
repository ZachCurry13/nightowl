import { api, make } from "./api.js";
import { dayLabel } from "./format.js";

const TAGS = ["teething", "sick", "vaccine", "travel", "growth spurt", "new routine", "hot room", "late nap", "left foot", "right foot"];

// Night page: tags and a note for this night.
export async function notesCard(date) {
  const [notes, room] = await Promise.all([api(`/api/notes?from=${date}&to=${date}`), api(`/api/room?date=${date}`)]);
  const saved = notes[date] || { tags: [], note: "" };
  const card = make("div", "card"), chips = make("div", "chips"), on = new Set(saved.tags);
  card.append(make("h2", "", "Notes for this night"));
  for (const t of TAGS) {
    const c = make("button", "chip" + (on.has(t) ? " on" : ""), t);
    c.onclick = () => { on.has(t) ? on.delete(t) : on.add(t); c.classList.toggle("on", on.has(t)); };
    chips.append(c);
  }
  const note = make("textarea"); note.rows = 2; note.maxLength = 500; note.value = saved.note; note.placeholder = "Anything that explains the night (optional)"; note.setAttribute("aria-label", "Note for this night");
  const temp = make("input"); temp.type = "number"; temp.step = "0.5"; temp.inputMode = "decimal"; temp.value = room.night ?? ""; temp.setAttribute("aria-label", "Room temperature for this night");
  temp.placeholder = room.usual ? `usual ${room.usual.lo === room.usual.hi ? room.usual.lo : `${room.usual.lo}–${room.usual.hi}`}` : "°F (optional)";
  const tempRow = make("label", "check"); tempRow.append("Room temperature this night (°F), only if it was not the usual", temp);
  const msg = make("p", "sub"), save = make("button", "primary", "Save");
  save.onclick = async () => {
    try { await api("/api/notes", { date, tags: [...on], note: note.value }); await api("/api/room", { date, night: temp.value === "" ? null : +temp.value }); msg.textContent = "Saved."; }
    catch (e) { msg.textContent = e.message; }
  };
  card.append(chips, note, tempRow, save, msg);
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
