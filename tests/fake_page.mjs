// Just enough of a web page for the camera screens to run in Node: elements with children, attributes and events, a clock that only moves when told to, and a server that answers what
// a test says. An SVG element has no `hidden` property here, exactly as in a browser: setting one does nothing you can see.
export const server = { answers: {}, asked: [] };   // path -> object to answer with, or a function; a missing one is a server that cannot be reached
let now = 1_800_000_000_000, id = 0;
const timers = new Map();
Date.now = () => now;
globalThis.setInterval = (fn, ms) => { timers.set(++id, { fn, ms, at: now + ms, again: true }); return id; };
globalThis.setTimeout = (fn, ms = 0) => { timers.set(++id, { fn, ms, at: now + ms }); return id; };
globalThis.clearInterval = globalThis.clearTimeout = (n) => { timers.delete(n); };
const settle = async () => { for (let i = 0; i < 30; i++) await Promise.resolve(); await new Promise((r) => setImmediate(r)); };
export async function pass(ms) {   // let time go by, running what falls due on the way
  const end = now + ms;
  await settle();
  for (;;) {
    const next = [...timers].filter(([, t]) => t.at <= end).sort((a, b) => a[1].at - b[1].at)[0];
    if (!next) break;
    const [n, t] = next;
    now = t.at; t.again ? (t.at += t.ms) : timers.delete(n);
    t.fn(); await settle();
  }
  now = end; await settle();
}

class El {
  constructor(tag, svg = false) {
    Object.assign(this, { tagName: tag.toUpperCase(), svg, kids: [], attrs: {}, on: {}, className: "", dataset: {}, parentElement: null, currentTime: 0, buffered: { length: 0 }, style: { setProperty(k, v) { this[k] = v; } } });
    if (!svg) Object.defineProperty(this, "hidden", { get: () => "hidden" in this.attrs, set: (v) => this.toggleAttribute("hidden", !!v) });
    this.classList = { list: () => this.className.split(" ").filter(Boolean), contains: (c) => this.classList.list().includes(c), add: (c) => { if (!this.classList.contains(c)) this.className += ` ${c}`; },
      remove: (c) => { this.className = this.classList.list().filter((x) => x !== c).join(" "); }, toggle: (c, on = !this.classList.contains(c)) => { this.classList[on ? "add" : "remove"](c); return on; } };
  }
  get firstChild() { return this.kids[0] ?? null; }
  get children() { return this.kids.filter((k) => k instanceof El); }
  get textContent() { return this.kids.map((k) => (k instanceof El ? k.textContent : k)).join(""); }
  set textContent(t) { this.replaceChildren(...(t === "" ? [] : [String(t)])); }
  append(...nodes) { for (const n of nodes) { if (n instanceof El) { n.remove(); n.parentElement = this; } this.kids.push(n instanceof El ? n : String(n)); } }
  appendChild(n) { this.append(n); return n; }
  prepend(...nodes) { const rest = this.kids; this.kids = []; this.append(...nodes); this.kids.push(...rest); }
  after(...nodes) { const p = this.parentElement; for (const n of nodes) { n.remove(); n.parentElement = p; } p.kids.splice(p.kids.indexOf(this) + 1, 0, ...nodes); }
  replaceWith(...nodes) { this.after(...nodes); this.remove(); }
  replaceChildren(...nodes) { for (const k of this.children) k.parentElement = null; this.kids = []; this.append(...nodes); }
  remove() { if (this.parentElement) { this.parentElement.kids = this.parentElement.kids.filter((k) => k !== this); this.parentElement = null; } }
  setAttribute(k, v) { this.attrs[k] = String(v); if (k === "class") this.className = String(v); }
  getAttribute(k) { return this.attrs[k] ?? null; }
  toggleAttribute(k, on = !(k in this.attrs)) { on ? (this.attrs[k] = "") : delete this.attrs[k]; return on; }
  addEventListener(k, fn) { (this.on[k] ||= []).push(fn); }
  fire(k, e = {}) { (this.on[k] || []).forEach((fn) => fn(e)); this["on" + k]?.(e); }
  play() { this.playing = true; return Promise.resolve(); }
  pause() { this.playing = false; }
  load() {}
  removeAttribute(k) { delete this.attrs[k]; }
  get isConnected() { return this === document.body || !!this.parentElement?.isConnected; }
  get clientWidth() { return this.width ?? 0; }
  getBoundingClientRect() { const w = this.width ?? 0, h = this.height ?? 0; return { left: 0, top: 0, width: w, height: h, right: w, bottom: h }; }
  get offsetParent() { return this.isConnected && this.shown !== false ? document.body : null; }
  all(test) { return this.children.flatMap((c) => [...(test(c) ? [c] : []), ...c.all(test)]); }
  button(label) { return this.all((e) => e.tagName === "BUTTON" && e.textContent === label)[0]; }
  querySelector(sel) { const [tag, cls] = sel.split("."); return this.all((e) => (!tag || e.tagName === tag.toUpperCase()) && (!cls || e.classList.contains(cls)))[0] || null; }
  // What a person would see: not switched off by an attribute, here or further up.
  get visible() { return !("hidden" in this.attrs) && (!this.parentElement || this.parentElement === document.body || this.parentElement.visible); }
}

const listeners = {}, onPage = {};
globalThis.document = { hidden: false, fullscreenElement: null, documentElement: new El("html"), createElement: (t) => new El(t), createElementNS: (_, t) => new El(t, true),
  getElementById: (n) => document.body.all((e) => e.attrs.id === n)[0] || null, addEventListener: (k, fn) => { (listeners[k] ||= []).push(fn); }, removeEventListener: (k, fn) => { listeners[k] = (listeners[k] || []).filter((x) => x !== fn); },
  fire: (k, e = {}) => (listeners[k] || []).forEach((fn) => fn(e)) };
document.body = new El("body");
document.querySelector = (s) => (s[0] === "#" ? document.getElementById(s.slice(1)) : document.body.querySelector(s.replace(/\[.*/, "")));
Object.assign(globalThis, {
  addEventListener: (k, fn) => { (onPage[k] ||= []).push(fn); }, removeEventListener: (k, fn) => { onPage[k] = (onPage[k] || []).filter((x) => x !== fn); }, dispatchEvent: (e) => (onPage[e.type] || []).forEach((fn) => fn(e)), innerWidth: 400, innerHeight: 800, HTMLCanvasElement: class {}, HTMLVideoElement: class {}, matchMedia: () => ({ matches: true }), getComputedStyle: () => ({ getPropertyValue: () => "" }),
  IntersectionObserver: class { constructor(fn) { this.fn = fn; } observe() { this.fn([{ isIntersecting: true }]); } },
  localStorage: { m: {}, getItem(k) { return this.m[k] ?? null; }, setItem(k, v) { this.m[k] = String(v); }, removeItem(k) { delete this.m[k]; } },
  location: { replace() {}, origin: "https://nightowl.example.com", protocol: "https:" }, sounds: [],
  Audio: class extends El { constructor() { super("audio"); this.playing = false; sounds.push(this); } },
  AudioContext: class { constructor() { this.currentTime = 0; } resume() {} createOscillator() { globalThis.beeps = (globalThis.beeps || 0) + 1; return { frequency: {}, connect() {}, start() {}, stop() {} }; } createGain() { return { gain: { setValueAtTime() {}, exponentialRampToValueAtTime() {} }, connect() {} }; } },
  fetch: async (path, opts = {}) => {
    const key = path.split("?")[0]; server.asked.push(key); server.options = opts;
    if (server.slow?.(key)) await new Promise((_, no) => opts.signal?.addEventListener("abort", () => no(new Error("too slow"))));   // never answers
    const a = typeof server.answers[key] === "function" ? server.answers[key](opts.body && JSON.parse(opts.body)) : server.answers[key];
    if (a === undefined) throw new TypeError("cannot reach the server");
    if (a.getReader) return { ok: true, status: 200, headers: {}, body: a };   // a stream
    const status = a.status_ ?? 200;   // status_: answer with this error instead
    return { ok: status < 400, status, headers: {}, json: async () => structuredClone(a), text: async () => a.text_ ?? "", blob: async () => new Blob([JSON.stringify(a)]) };
  },
});
Object.defineProperty(globalThis, "navigator", { value: {}, configurable: true });
