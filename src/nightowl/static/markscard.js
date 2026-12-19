import { api, make } from "./api.js";
import { toast } from "./fold.js";

// Quick notes on what really happened. They change nothing on their own: NightOwl uses them to check the sock's state and its own guess.
const STATES = [["Rocking him", "rocking"], ["Asleep now", "asleep"], ["He woke", "woke"], ["Feeding", "feeding"], ["Done feeding", "fed"]];
const QUICK = [["Asleep now", "asleep"], ["He woke", "woke"], ["Feeding", "feeding"]];
const AGO = [[0, "Just now"], [5, "5 min ago"], [10, "10 min ago"]];
const when = (t) => new Date(t * 1000).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
export const markText = (m) => (m.kind === "position" ? `on his ${m.value}` : m.kind === "foot" ? `sock on ${m.value} foot` : { rocking: "rocking", asleep: "asleep", woke: "woke", feeding: "feeding", fed: "done feeding" }[m.kind]);
const text = markText;

export function marksCard() {
  const card = make("div", "card"), list = make("p", "sub"), ago = make("select", "");
  ago.setAttribute("aria-label", "When it happened");
  for (const [m, label] of AGO) ago.append(new Option(label, m));
  const row = (items) => { const r = make("div", "row"); r.style.flexWrap = "wrap"; r.style.gap = "8px"; r.append(...items); return r; };
  const post = (kind, value = "") => api("/api/marks", { kind, value, ago: Number(ago.value) }).then((d) => { show(d); toast("Noted"); }).catch((e) => alert(e.message));
  const chip = (label, kind, value) => { const b = make("button", "chip", label); b.onclick = () => post(kind, value); return b; };
  const undo = make("button", "link", "Undo last");
  undo.onclick = () => api("/api/marks/undo", {}).then(show);
  function show(d) { list.textContent = d.marks.length ? `Last: ${d.marks.slice(0, 3).map((m) => `${text(m)} at ${when(m.ts)}`).join(", ")}. ` : "Nothing noted yet. "; list.append(undo); }
  // The three most used marks are big and one tap; everything else is behind "More marks".
  const big = row(QUICK.map(([l, k]) => { const b = chip(l, k); b.classList.add("quick"); return b; })), more = make("div", "");
  more.hidden = true;
  more.append(row(STATES.filter(([, k]) => !QUICK.some(([, q]) => q === k)).map(([l, k]) => chip(l, k))), make("p", "sub", "Which way he is lying or held:"),
    row(["back", "left side", "right side", "tummy", "held"].map((p) => chip(p[0].toUpperCase() + p.slice(1), "position", p))),
    make("p", "sub", "Which foot the sock is on (set it when you put it on):"), row([chip("Left foot", "foot", "left"), chip("Right foot", "foot", "right")]));
  const toggle = make("button", "chip", "More marks ▸");
  toggle.onclick = () => { more.hidden = !more.hidden; toggle.textContent = more.hidden ? "More marks ▸" : "Fewer marks ▾"; };
  card.append(make("h2", "", "Note what's happening"), make("p", "sub", "Tap when you know. This helps NightOwl learn how the sock reads him. A feeding counts as awake in the totals."),
    big, row([toggle, ago]), more, list);
  api("/api/marks").then(show).catch(() => {});
  return card;
}
