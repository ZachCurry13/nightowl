import { clockTime } from "./api.js";

// Night page: say where readings are missing and why, so a restart does not look like a sock problem.
export function gapsText(gaps) {
  if (!gaps || !gaps.length) return "";
  const total = gaps.reduce((n, g) => n + g.minutes, 0), restarts = gaps.filter((g) => g.restart).length;
  const list = gaps.slice(0, 4).map((g) => `${clockTime(g.start)} to ${clockTime(g.end)} (${g.minutes} min${g.restart ? ", NightOwl restarted" : ""})`).join("; ");
  return `Missing readings: ${gaps.length} gap${gaps.length === 1 ? "" : "s"}, ${total} min in all${restarts ? `, ${restarts} from a NightOwl restart` : ""}. ${list}${gaps.length > 4 ? "; and more" : ""}.`;
}
