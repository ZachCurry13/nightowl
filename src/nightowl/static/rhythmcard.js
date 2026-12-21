import { api, make } from "./api.js";
import { clockOfNight, hm } from "./format.js";

const list = (xs) => (xs.length < 2 ? xs.join("") : `${xs.slice(0, -1).join(", ")} and ${xs.at(-1)}`);

// Trends page: when the baby usually falls asleep and wakes in the night (the likely feeding times).
export async function rhythmCard() {
  const r = await api("/api/rhythm"), card = make("div", "card");
  card.append(make("h2", "", "Sleep and feeding rhythm"));
  if (!r.enough) { card.append(make("p", "sub", `Needs ${r.need} nights with enough data in the last 14 (so far ${r.nights}).`)); return card; }
  card.append(make("p", "", `Usually falls asleep around ${clockOfNight(r.bed_median)}, give or take ${r.bed_spread} min.`));
  card.append(make("p", "", r.usual_wakes.length
    ? `Usually wakes around ${list(r.usual_wakes.map((w) => `${clockOfNight(w.minutes)} (${w.nights} of ${r.nights} nights)`))}.`
    : "No wake-up time repeats on enough nights yet."));
  card.append(make("p", "sub", `About ${r.wakes_per_night} wake-ups a night. Longest unbroken sleep is usually ${hm(r.longest_median)}.`));
  card.append(make("p", "sub", `A wake-up is ${r.wake_min}+ minutes awake between sleeps, from the sock's own reading, over the last ${r.days} days. It is a guess: compare it with the nights you remember.`));
  return card;
}
