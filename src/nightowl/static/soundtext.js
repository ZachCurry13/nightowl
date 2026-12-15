const clock = (t) => new Date(t * 1000).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });

// "Sound played 8:40 PM to 9:40 PM (Rain) · Room usually 66 to 67°F", under the Night chart.
export function soundText(sound, room, names) {
  const plays = (sound || []).map((e) => `${clock(e.start)} to ${e.stop ? clock(e.stop) : "still playing"}${names[e.name] || e.name.startsWith("pack-") ? ` (${names[e.name] || e.name.slice(5)})` : ""}`);
  return [plays.length ? `Nursery sound: ${plays.join(", ")}` : "", room].filter(Boolean).join(" · ");
}
