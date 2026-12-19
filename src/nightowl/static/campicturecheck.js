import { api, make } from "./api.js";
import { button, fail, row } from "./camsetup.js";

// The Picture check test: the camera's picture right now goes to your own AI server and the answers are shown here. Nothing is saved.
export function pictureCheck(d, toggle, set) {
  const out = make("div", ""), go = button("Check this picture now", () => {
    go.disabled = true; out.replaceChildren(make("p", "sub", "Asking the AI server. This can take several seconds..."));
    api("/api/camera/picturecheck", {}).then((r) => {
      const grid = make("div", "res");
      for (const [label, value] of r.answers) grid.append(make("span", "sub", label), make("b", "", value));
      out.replaceChildren(grid, make("p", "sub", `Model: ${r.model} · took ${r.seconds} s. This is a guess from one picture: compare it with what you see. The infrared night picture is the hardest.`));
    }).catch((e) => { out.replaceChildren(make("p", "sub", e.message || "The check did not work.")); fail(e); }).finally(() => { go.disabled = false; });
  }, "chip on");
  return [make("p", "sub", "Picture check: sends the picture the camera shows right now to your AI server and shows its answers here. Nothing is saved and nothing leaves your network. Use it to see whether the model is any good on your nursery, at night and in the daytime, before trusting it."),
    row(go), out,
    toggle("Also ask about a covered face and the blanket", d.look_more, "Only used by this test for now: it asks more questions, so it takes longer.", (v) => set({ look_more: v }))];
}
