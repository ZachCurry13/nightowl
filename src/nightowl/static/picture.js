import { hm, clockOfNight, dayLabel } from "./format.js";

// Draws the month in review as one picture (a download), using the theme's colors.
export function reviewPicture(r, title) {
  const c = document.createElement("canvas"), g = c.getContext("2d"), css = getComputedStyle(document.documentElement), v = (n) => css.getPropertyValue(n).trim();
  c.width = 1080; c.height = 1350;
  g.fillStyle = v("--page"); g.fillRect(0, 0, c.width, c.height);
  const font = (px, w = 500) => { g.font = `${w} ${px}px ${v("--font-body")}`; };
  const text = (s, x, y, color, px, w) => { font(px, w); g.fillStyle = color; g.fillText(s, x, y); };
  const [name] = title.split(" ");
  text("NightOwl", 80, 120, v("--text-muted"), 40);
  text(name, 80, 250, v("--main-button"), 130, 600);
  text("in review", 80, 320, v("--text"), 56);
  const facts = [["Average night asleep", hm(r.avg_asleep_min), "--text"], ["Average heart rate", r.avg_hr == null ? "—" : `${Math.round(r.avg_hr)} bpm`, "--line-heart"],
    ["Usual bedtime", r.bed_median == null ? "—" : clockOfNight(r.bed_median), "--text"], ["Calmest night", r.calmest ? dayLabel(r.calmest.date) : "—", "--text"]];
  facts.forEach(([label, value, color], i) => {
    const y = 470 + i * 200;
    g.fillStyle = v("--card"); g.beginPath(); g.roundRect(80, y - 70, 920, 170, 40); g.fill();
    text(label, 120, y - 10, v("--text-muted"), 36); text(value, 120, y + 70, v(color), 84, 600);
  });
  text(`${r.nights_used} nights tracked`, 80, 1290, v("--text-muted"), 36);
  return new Promise((done) => c.toBlob(done, "image/png"));
}
