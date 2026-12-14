// Small formatting helpers. Public (the share page uses them), so no login-only imports here.
export const hm = (min) => (min == null ? "—" : `${Math.floor(min / 60)} h ${String(Math.round(min % 60)).padStart(2, "0")} m`);

// Minutes after noon (how a night is counted) -> clock time.
export const clockOfNight = (min) => {
  const m = (720 + min) % 1440, h = Math.floor(m / 60);
  return `${((h + 11) % 12) + 1}:${String(Math.round(m % 60)).padStart(2, "0")} ${h < 12 ? "AM" : "PM"}`;
};

export const dayLabel = (iso) => new Date(iso + "T12:00:00").toLocaleDateString([], { month: "short", day: "numeric" });

export function ago(sec) {
  if (sec < 90) return `${sec} s ago`;
  if (sec < 5400) return `${Math.round(sec / 60)} min ago`;
  return `${Math.round(sec / 3600)} h ago`;
}
export const num = (v, d = 0) => (v == null ? "—" : Number(v).toFixed(d));
