// Small formatting helpers. Public (the share page uses them), so no login-only imports here.

// What the camera noticed, in a few words. A crying score is the sound model's own number, not a chance in percent.
export const camText = (c) => ({ motion: "movement", sound: "loud sound", cry: `crying (score ${c.value})`, pose: `position ${c.value}` }[c.kind] || c.value);
// A position by name, in a few words. "side" is all the camera can tell.
export const lying = (name) => (name === "side" ? "on one side" : `on the ${name}`);
// A note made by hand, in a few words, for the night chart and the note card.
export const markText = (m) => (m.kind === "position" ? (m.value === "held" ? "held" : lying(m.value)) : m.kind === "foot" ? `sock on the ${m.value} foot` : { rocking: "rocking", asleep: "asleep", woke: "woke up", feeding: "feeding", fed: "done feeding" }[m.kind]);

export const hm = (min) => { if (min == null) return "—"; const t = Math.round(min); return `${Math.floor(t / 60)} h ${String(t % 60).padStart(2, "0")} m`; };

// Minutes after noon (how a night is counted) -> clock time.
export const clockOfNight = (min) => {
  const m = (720 + min) % 1440, h = Math.floor(m / 60);
  return `${((h + 11) % 12) + 1}:${String(Math.round(m % 60)).padStart(2, "0")} ${h < 12 ? "AM" : "PM"}`;
};

// Skin temperature: the unit is learned from a thermometer check (Settings, Device); until then whole degrees Celsius is assumed.
let skinUnit = "celsius";
export const setSkinUnit = (u) => { skinUnit = u; };
export const skinF = (v) => (v == null ? null : ({ celsius: v * 9 / 5 + 32, celsius_tenths: v / 10 * 9 / 5 + 32, fahrenheit: v, fahrenheit_tenths: v / 10 })[skinUnit] ?? v * 9 / 5 + 32);

export const dayLabel = (iso) => new Date(iso + "T12:00:00").toLocaleDateString([], { month: "short", day: "numeric" });

export function ago(sec) {
  if (sec < 90) return `${sec} s ago`;
  if (sec < 5400) return `${Math.round(sec / 60)} min ago`;
  return `${Math.round(sec / 3600)} h ago`;
}
export const num = (v, d = 0) => (v == null ? "—" : Number(v).toFixed(d));
