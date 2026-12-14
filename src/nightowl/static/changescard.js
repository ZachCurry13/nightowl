import { api, make } from "./api.js";
import { clockOfNight, hm } from "./format.js";

const SHOW = { bed_min: (v) => clockOfNight(v), asleep_min: (v) => hm(v), avg_hr: (v) => `${Math.round(v)} bpm`, avg_ox: (v) => `${v.toFixed(1)}%` };
const WORDS = { bed_min: ["earlier", "later"], asleep_min: ["less sleep", "more sleep"], avg_hr: ["lower", "higher"], avg_ox: ["lower", "higher"] };

// Trends page: the last seven nights against the seven before.
export async function changesCard() {
  const r = await api("/api/changes"), card = make("div", "card");
  card.append(make("h2", "", "What changed this week"));
  if (!r.enough) { card.append(make("p", "sub", `Needs at least 3 nights with enough data in each of the last two weeks (this week ${r.nights[0]}, the week before ${r.nights[1]}).`)); return card; }
  for (const i of r.items) {
    const size = i.key === "bed_min" || i.key === "asleep_min" ? `${Math.abs(Math.round(i.diff))} min` : Math.abs(i.diff).toFixed(1) + (i.key === "avg_hr" ? " bpm" : " points");
    const line = i.notable ? `${i.label}: ${size} ${WORDS[i.key][i.diff < 0 ? 0 : 1]} than the week before (${SHOW[i.key](i.before)} to ${SHOW[i.key](i.now)}).` : `${i.label}: about the same (${SHOW[i.key](i.now)}).`;
    card.append(make("p", i.notable ? "" : "sub", line));
  }
  card.append(make("p", "sub", `Based on ${r.nights[0]} and ${r.nights[1]} nights. Small changes are normal; this is not medical advice.`));
  return card;
}
