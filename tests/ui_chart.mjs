// Reading a chart with a finger, against the pretend page (fake_page.mjs). UI is a folder with a copy of the page's scripts. Prints "ok" or throws.
import assert from "node:assert/strict";
import { pass } from "./fake_page.mjs";

const load = (f) => import(new URL(f, `file://${process.env.UI}/`));
const { nightChart } = await load("nightchart.js"), { lineChart } = await load("charts.js");
const T0 = 1_800_000_000, W = 400, text = (e) => e.textContent;
const names = { 0: "unknown", 1: "awake", 8: "light", 15: "deep" };
const night = (from, n) => ({ sleep_names: names, band: [], marks: [{ ts: from + 600, kind: "feeding", value: "" }], cam: [{ ts: from + 600, kind: "motion", value: "9" }, { ts: from + 660, kind: "cry", value: "61" }],
  series: Array.from({ length: n }, (_, i) => ({ t: from + i * 60, hr: 110 + (i % 10), ox: 99, movement: i % 5, sleep: i % 40 < 5 ? 0 : 8 })) });
const card = document.createElement("div"), svg = document.createElementNS("", "svg"), other = document.createElementNS("", "svg");
document.body.append(card); card.append(svg, other);
svg.width = other.width = W;
nightChart(svg, night(T0, 300));
const bar = card.children[1], line = () => svg.querySelector("g.cursor"), shown = () => text(bar.querySelector(".moment-time"));
const finger = (what, x, ms = 0) => svg["onpointer" + what]({ pointerType: "touch", clientX: x, clientY: 50, timeStamp: ms });

// ---- scrolling past the chart ----
finger("down", 200); finger("move", 203); finger("cancel", 203);   // the browser takes the finger for scrolling: no click follows
assert.deepEqual([bar.visible, line()], [false, null], "a finger that scrolls draws nothing (it used to draw a line at once)");

// ---- one exact moment ----
svg.onclick({ clientX: 200 });
assert.ok(bar.visible && line(), "a tap picks a moment");
const first = shown();
assert.match(text(bar), /\d+ bpm99% oxygen/);
bar.button("▶").onclick();
assert.notEqual(shown(), first, "an arrow steps one reading");
bar.button("◀").onclick();
assert.equal(shown(), first, "and back");

finger("down", 100, 0);
for (const [x, ms] of [[104, 20], [120, 60], [180, 200], [181, 500]]) finger("move", x, ms);
const picked = shown();
finger("move", 188, 660); finger("up", 188, 670);   // lifting a finger nudges it
assert.equal(shown(), picked, "the moment stays where the finger rested, not where it slid off");

// ---- new readings, another night, another chart ----
nightChart(svg, night(T0, 301));
assert.ok(bar.visible && line(), "the moment stays when newer readings arrive");
lineChart(other, Array.from({ length: 50 }, (_, i) => ({ t: T0 + i * 60, v: i })), "--x", String);
other.onclick({ clientX: 200 });
assert.equal(bar.visible, false, "only one chart holds a moment");
svg.onclick({ clientX: 200 });
bar.button("✕").onclick();
assert.deepEqual([bar.visible, line()], [false, null], "✕ shows the whole chart again");
svg.onclick({ clientX: 200 });
nightChart(svg, night(T0 + 86400, 300));
assert.equal(bar.visible, false, "another night starts clean");
svg.onclick({ clientX: 200 });
nightChart(svg, { ...night(T0, 300), series: [] });
assert.equal(bar.visible, false, "a night without readings has no moment");

// ---- two graphs in one page ----
svg.id = "one"; other.id = "two";
const stripes = (chart) => { nightChart(chart, night(T0, 300)); return chart.all((e) => e.tagName === "PATTERN")[0].getAttribute("id"); };
assert.notEqual(stripes(svg), stripes(other), "each graph has stripes of its own: with one name for both, the Night page used the hidden ones and showed a gap without stripes");
assert.ok(svg.all((e) => e.tagName === "RECT").some((e) => e.getAttribute("fill") === `url(#${stripes(svg)})`), "and draws with them");

// ---- the words ----
nightChart(svg, night(T0, 300));
const labels = svg.all((e) => e.tagName === "TEXT").map(text);
for (const want of ["Heart rate (bpm)", "Oxygen (%)", "Restlessness", "Sleep", "Camera: movement above, sound below (red: crying)", "Your notes", "feeding"]) assert.ok(labels.includes(want), `${want} in ${labels.join(" | ")}`);
nightChart(svg, { ...night(T0, 300), cam: [{ ts: T0 + 600, kind: "pose", value: "back" }] });
assert.ok(!svg.all((e) => e.tagName === "TEXT").some((e) => text(e).startsWith("Camera")), "no empty camera row when the camera only noted positions");
svg.onclick({ clientX: 34 + (356 * 600) / 17940 });
assert.match(text(bar), /camera: /, "a tap still says the position");
nightChart(svg, night(T0, 300));
const said = () => { svg.onclick({ clientX: 0 + 34 }); return text(bar); };
assert.match(said(), /no sleep reading/, "no sleep reading is said in words, not drawn as awake");
await pass(10);
console.log("ok");
process.exit(0);
