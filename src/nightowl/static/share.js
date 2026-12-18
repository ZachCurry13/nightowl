// The public share page: one frozen night or month, no menu, no other pages.
import { nightChart } from "./nightchart.js";
import { renderDeck } from "./slides.js";
import { hm, setSkinUnit } from "./format.js";
import { nightCards } from "./nightcards.js";

const main = document.querySelector("main");
const text = (tag, cls, t) => { const e = document.createElement(tag); e.className = cls; e.textContent = t; return e; };

async function show() {
  const r = await fetch(location.pathname.replace(/\/$/, "") + "/data", { cache: "no-store" });
  if (!r.ok) return main.replaceChildren(text("p", "sub", await r.text()));
  const s = await r.json(), wrap = document.createElement("div");
  wrap.className = "review-wrap";
  wrap.append(text("p", "shared-note", "Shared from NightOwl · read-only"));
  if (s.kind === "review") {
    const box = document.createElement("div");
    wrap.append(box);
    main.replaceChildren(wrap);
    return renderDeck(box, s.data, s.title);
  }
  const card = document.createElement("div"), svg = document.createElementNS("http://www.w3.org/2000/svg", "svg"), m = s.data.summary;
  card.className = "card";
  setSkinUnit(s.data.skin_unit || "celsius");
  card.append(text("h2", "", s.title), svg, text("p", "sub", `Asleep ${hm(m.asleep_min)} · average heart rate ${m.avg_hr == null ? "—" : Math.round(m.avg_hr)} bpm · lowest oxygen ${m.min_ox == null ? "—" : Math.round(m.min_ox)}%`));
  wrap.append(card);
  main.replaceChildren(wrap);
  nightChart(svg, s.data);
  const more = document.createElement("div");
  wrap.append(more);
  nightCards(more, s.data);
}
show().catch(() => main.replaceChildren(text("p", "sub", "Could not load this page.")));
