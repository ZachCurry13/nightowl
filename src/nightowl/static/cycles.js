import { hm } from "./format.js";

const clock = (t) => new Date(t * 1000).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
const MAX_GAP = 300;

// Minutes in each sleep state across a set of readings (readings less than 5 minutes apart), and when the current stretch began.
export function cycles(series, names) {
  const total = { awake: 0, light: 0, deep: 0 };
  for (let i = 0; i < series.length - 1; i++) {
    const gap = series[i + 1].t - series[i].t, name = names[String(series[i].sleep)];
    if (gap <= MAX_GAP && name in total) total[name] += gap / 60;
  }
  const last = series.at(-1);
  let since = last && last.t;
  for (let i = series.length - 2; i >= 0 && last; i--) {
    if (series[i].sleep !== last.sleep || series[i + 1].t - series[i].t > MAX_GAP) break;
    since = series[i].t;
  }
  return { total, since, name: last && names[String(last.sleep)] };
}

// "Deep since 8:46 PM · Awake — · Light 7 min · Deep 8 min", like the Owlet app's sleep cycles.
export function cyclesText(series, names) {
  if (series.length < 2) return "";
  const c = cycles(series, names), t = (m) => (m < 0.5 ? "—" : m < 60 ? `${Math.round(m)} min` : hm(m));
  const now = c.name && c.name !== "unknown" ? `${c.name[0].toUpperCase()}${c.name.slice(1)} since ${clock(c.since)} · ` : "";
  return `${now}Awake ${t(c.total.awake)} · Light ${t(c.total.light)} · Deep ${t(c.total.deep)}`;
}
