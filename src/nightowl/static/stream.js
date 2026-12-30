// Plays sound or video that the page fetches itself, piece by piece: the only way to get it from the server's home address, and to stay close to "now".
const QUIET_MS = 10000;
export const canStream = () => typeof MediaSource === "function";

// The kind of video, read from the stream's own description of the camera's H.264; null while more of it is needed.
export function videoType(bytes) {
  const s = new TextDecoder("latin1").decode(bytes), i = s.indexOf("avcC");
  if (i >= 0 && bytes.length > i + 7) return `video/mp4; codecs="avc1.${[5, 6, 7].map((n) => bytes[i + n].toString(16).padStart(2, "0")).join("")}"`;
  return s.includes("moof") ? "video/unknown" : null;
}

// el: the <video> or <audio>. r: the answer that is still coming in. typeOf(bytes): what it is, or null to be asked again with more. behind: how many seconds it may lag before it jumps ahead.
// over(why) is called once when it has ended, for whatever reason ("kind": this browser cannot play it). Returns a function that ends it without a word.
export function playStream(el, r, typeOf, behind, over) {
  const ms = new MediaSource(), url = URL.createObjectURL(ms), rd = r.body.getReader(), queue = [];
  let sb = null, first = new Uint8Array(0), quiet = null, done = false;
  const end = (why) => {
    if (done) return;
    done = true; clearTimeout(quiet); rd.cancel().catch(() => {}); URL.revokeObjectURL(url);
    if (why !== undefined) over(why);
  };
  const pump = () => {
    if (done || sb.updating) return;
    try {
      const b = el.buffered, last = b.length ? b.end(b.length - 1) : 0;
      if (last - el.currentTime > behind) el.currentTime = last - 0.2;
      if (queue.length) sb.appendBuffer(queue.shift());
      else if (b.length && el.currentTime - b.start(0) > 30) sb.remove(0, el.currentTime - 10);   // what has been played is not kept
    } catch (e) { end(e.message); }
  };
  ms.addEventListener("sourceopen", async () => {
    try {
      for (;;) {
        clearTimeout(quiet); quiet = setTimeout(() => end("nothing came for a while"), QUIET_MS);
        const { done: closed, value } = await rd.read();
        if (done) return;
        if (closed) return end("it stopped");
        if (sb) queue.push(value);
        else {
          const all = new Uint8Array(first.length + value.length);
          all.set(first); all.set(value, first.length); first = all;
          const type = typeOf(first);
          if (!type) continue;
          if (!MediaSource.isTypeSupported(type)) return end("kind");
          sb = ms.addSourceBuffer(type); sb.onupdateend = pump; queue.push(first);
        }
        pump();
      }
    } catch (e) { end(e.message); }
  }, { once: true });
  el.src = url;
  return () => end();
}
