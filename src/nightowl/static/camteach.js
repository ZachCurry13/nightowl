import { api, make } from "./api.js";
import { button, fail } from "./camsetup.js";
import { toast } from "./fold.js";
import { ago, lying } from "./format.js";

// The camera teaches the sock: you say whether the AI was right about a picture, and see what the sock's position codes mean so far. A code gets a name only when you press "Use this".
const CHOICES = ["back", "left side", "right side", "tummy"], SAYS = { back: "on the back", side: "on one side", stomach: "on the tummy", empty: "no baby in the crib", unclear: "it cannot tell" };
const status = (card, text) => { const line = card.querySelector(".fold-head")?.querySelector("small"); if (line) line.textContent = text; };
const same = (c) => c.used === c.label || (c.label === "side" && /side$/.test(c.used || ""));   // the camera cannot tell left from right: "right side" chosen by hand stays
const cap = (t) => t[0].toUpperCase() + t.slice(1), FRESH_MS = 20000;

// on: whether the position check is switched on. Returns the two cards.
export function teachCards(on) {
  const ask = make("div", "card"), asked = make("div", ""), codes = make("div", "card"), found = make("div", "");
  let shown = null;

  // Is this right? A side needs left or right, which the camera cannot tell.
  function question(last) {
    const now = JSON.stringify([last?.ts, last?.answer]);
    if (now === shown) return;   // the picture stays while someone is looking at it
    shown = now;
    if (!last) return asked.replaceChildren(make("p", "sub", on ? "No picture yet. The AI looks every 2 minutes while the camera is on." : "Switch on the position check first."));
    const img = make("img", "cam-shot"), says = make("p", ""), grid = make("div", "cam-choice"), right = { back: "back", stomach: "tummy" }[last.word];
    const say = (position) => api("/api/camera/answer", { ts: last.ts, position }).then((d) => { toast("Noted"); draw(d); }).catch(fail);
    img.src = `/api/camera/looked?ts=${last.ts}`; img.alt = "The picture the AI was asked about";
    says.append("The camera AI says: ", make("b", "", SAYS[last.word] || last.word), make("span", "sub", ` · ${ago(Math.max(0, Math.round(Date.now() / 1000 - last.ts)))}`));
    for (const c of right ? [right, ...CHOICES.filter((x) => x !== right)] : CHOICES) grid.append(button(c === right ? `Yes, ${lying(c)}` : cap(c), () => say(c), c === (last.answer || right) ? "chip on" : "chip"));
    asked.replaceChildren(img, says, grid, make("p", "sub", last.answer ? `You said: ${lying(last.answer)}. The next picture comes in about 2 minutes.` : last.word === "side" ? "Which side? The camera cannot tell." : "Only answer when you can see it well."));
  }

  function table(d) {
    const rows = [], all = d.feet.flatMap((f) => f.codes), used = all.filter((c) => c.used).length, ready = all.filter((c) => !c.needs && !same(c)).length;
    status(codes, used || ready ? [used && `${used} in use`, ready && `${ready} ready to use`].filter(Boolean).join(", ") : "Nothing to use yet");
    if (d.asked) {
      rows.push(make("p", "sub", `You looked at ${d.asked} of the camera's answers: ${d.right} ${d.right === 1 ? "was" : "were"} right.`));
      status(ask, `The camera was right ${d.right} of ${d.asked} times`);
    }
    for (const f of d.feet) {
      rows.push(make("p", "cam-foot", `${cap(f.foot)} foot · ${f.nights} night${f.nights === 1 ? "" : "s"}`));
      for (const c of f.codes) {
        const r = make("div", "test-row"), text = make("div", "grow"), bar = make("div", "ptbar"), i = make("i", c.needs ? "" : "good"), used = same(c);
        const use = (label) => api("/api/position", { code: c.code, label, foot: f.foot }).then(() => { toast("Saved"); return load(); }).catch(fail);
        i.style.width = `${Math.round((100 * c.agree) / c.of)}%`; bar.append(i);
        text.append(make("b", "", `Code ${c.code}: ${used ? c.used : c.label}${c.needs ? "?" : ""}`), make("div", "sub", `${c.agree} of ${c.of} ${c.own ? "of your own answers" : "checks"} agree.${c.needs ? ` ${used ? `Not confirmed yet: ${c.needs}` : cap(c.needs)}.` : ""}${c.used && !used ? ` In use now as: ${c.used}.` : ""}`), bar);
        r.append(text, ...(used ? [make("span", "in-use", "✓ In use")] : c.needs ? [] : [button("Use this", () => use(c.label), "chip on")]), ...(c.used ? [button("Stop using it", () => use(""))] : []));
        rows.push(r);
      }
    }
    found.replaceChildren(...(rows.length ? rows : [make("p", "sub", "Nothing counted yet. It starts by itself while the position check is on and the sock is worn.")]));
  }

  const draw = (d) => { question(d.last); table(d); };
  const load = () => api("/api/camera/positions").then(draw);
  ask.append(make("h2", "", "Is this right?"), asked);
  codes.append(make("h2", "", "What the sock's codes mean so far"), make("p", "sub", "The camera teaches the sock. Each time the camera, or you, say how the baby lies, NightOwl notes which position code the sock shows then. Once enough checks agree you can use the name: Live and the Night page then say the position going by the sock alone, also when the camera is off. Each foot is counted apart; which foot it is goes by the date (odd days left, even days right), unless you note it on Live under More marks."), found);
  load().catch(() => {});
  const again = setInterval(() => { if (!ask.isConnected) clearInterval(again); else if (!document.hidden && ask.offsetParent) load().catch(() => {}); }, FRESH_MS);
  return [ask, codes];
}
