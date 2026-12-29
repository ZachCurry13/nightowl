// The page behind a link to join. The secret is the part of the link after #, which browsers never send along when they fetch a page, so it is in no log.
const form = document.getElementById("form"), err = document.getElementById("err"), pw = document.getElementById("p"), go = document.getElementById("go"), show = document.getElementById("show");
const token = location.hash.slice(1);
if (!token) { err.textContent = "Part of the link is missing. Open it again from the message it came in."; go.disabled = true; }

show.addEventListener("click", () => {
  const hidden = pw.type === "password";
  pw.type = hidden ? "text" : "password";
  show.textContent = hidden ? "Hide" : "Show";
  show.setAttribute("aria-pressed", String(hidden));
});

form.addEventListener("submit", async (e) => {
  e.preventDefault();
  err.textContent = "";
  go.disabled = true;
  try {
    const r = await fetch("/api/join", { method: "POST", headers: { "Content-Type": "application/json", "X-NightOwl": "1" }, body: JSON.stringify({ token, name: form.username.value, password: pw.value }) });
    if (r.ok) { location.replace("/"); return; }
    err.textContent = r.status < 500 ? await r.text() : "That did not work. Try again in a minute.";
  } catch {
    err.textContent = "Can't reach NightOwl.";
  }
  go.disabled = false;
});
