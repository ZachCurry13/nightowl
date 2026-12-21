"""A pretend camera that speaks just enough RTSP (over TCP, on this computer only) for the real ffmpeg to play it: G.711 sound, and a video track that is
listed so a test can see whether it was asked for. `asked` holds the tracks each client set up; `sent` counts the bytes sent per track."""
import asyncio
import base64
import math
import re
import struct
import subprocess

RATE, STEP = 8000, 160   # G.711: 8 kHz, 20 ms a packet


def ulaw(sample: int) -> int:
    sign, mag = (0x80, -sample) if sample < 0 else (0, sample)
    mag = min(mag, 32635) + 132
    exp = max(0, mag.bit_length() - 8)
    return ~(sign | exp << 4 | mag >> exp + 3 & 15) & 0xFF


def tone(level: float, hz: int = 440) -> bytes:
    """One second of a tone as G.711; level 0 to 1."""
    return bytes(ulaw(int(level * 32000 * math.sin(2 * math.pi * hz * i / RATE))) for i in range(RATE))


def clip(size: str = "320x180", seconds: int = 2, fps: int = 15) -> list[list[bytes]]:
    """A short moving test picture as H.264, one list of units per frame (made by the local ffmpeg)."""
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", f"testsrc2=s={size}:r={fps}", "-t", str(seconds), "-c:v", "libx264", "-preset", "ultrafast",
                          "-pix_fmt", "yuv420p", "-x264-params", "slices=1:sliced-threads=0:threads=1", "-g", str(fps), "-f", "h264", "-"], capture_output=True, check=True, timeout=60).stdout
    frames, now = [], []
    for unit in (u for u in re.split(b"\x00\x00\x00\x01|\x00\x00\x01", raw) if u):
        now.append(unit)
        if unit[0] & 31 in (1, 5):   # the picture itself ends a frame
            frames.append(now)
            now = []
    return frames


def rtp(kind: int, seq: int, stamp: int, body: bytes, last: bool = True) -> bytes:
    return struct.pack("!BBHII", 0x80, kind | (0x80 if last else 0), seq & 0xFFFF, stamp & 0xFFFFFFFF, 7) + body


class FakeCamera:
    """`sound` is one second of G.711 that repeats (None: the camera lists no sound). `video` is a list of (list of H.264 units) per frame, sent at `fps`."""

    def __init__(self, sound: bytes | None = None, video: list | None = None, fps: int = 15, only_together: bool = False):
        self.sound, self.video, self.fps, self.only_together = sound, video or [], fps, only_together
        self.asked: list[list[str]] = []
        self.sent = {"audio": 0, "video": 0}
        self.open = 0

    async def __aenter__(self):
        self.server = await asyncio.start_server(self._client, "127.0.0.1", 0)
        self.port = self.server.sockets[0].getsockname()[1]
        return self

    async def __aexit__(self, *_):
        self.server.close()

    def _sdp(self) -> str:
        sets = [u for f in self.video[:1] for u in f if u[0] & 31 in (7, 8)]
        sprop = ";sprop-parameter-sets=" + ",".join(base64.b64encode(u).decode() for u in sets) if sets else ""
        out = f"v=0\r\no=- 1 1 IN IP4 127.0.0.1\r\ns=cam\r\nt=0 0\r\nm=video 0 RTP/AVP 96\r\na=rtpmap:96 H264/90000\r\na=fmtp:96 packetization-mode=1{sprop}\r\na=control:video\r\n"
        return out + ("m=audio 0 RTP/AVP 0\r\na=rtpmap:0 PCMU/8000\r\na=control:audio\r\n" if self.sound is not None else "")

    async def _client(self, reader, writer):
        tracks, jobs = {}, []
        self.open += 1
        try:
            while True:
                first = await reader.readexactly(1)
                if first == b"$":   # the player's own reports, mixed in with its requests
                    _, n = struct.unpack("!BH", await reader.readexactly(3))
                    await reader.readexactly(n)
                    continue
                head = (first + await reader.readuntil(b"\r\n\r\n")).decode()
                verb, url = head.split(" ", 2)[:2]
                seq = next(ln.split(":", 1)[1].strip() for ln in head.split("\r\n") if ln.lower().startswith("cseq"))
                extra, body = "Session: 1\r\n", ""
                if verb == "OPTIONS":
                    extra = "Public: OPTIONS, DESCRIBE, SETUP, PLAY, TEARDOWN\r\n"
                elif verb == "DESCRIBE":
                    body = self._sdp()
                    extra = f"Content-Base: {url}/\r\nContent-Type: application/sdp\r\nContent-Length: {len(body)}\r\n"
                elif verb == "SETUP":
                    name = url.rsplit("/", 1)[1]
                    tracks[name] = 2 * len(tracks)
                    extra += f"Transport: RTP/AVP/TCP;unicast;interleaved={tracks[name]}-{tracks[name] + 1}\r\n"
                elif verb == "PLAY":
                    self.asked.append(sorted(tracks))
                    if self.only_together and len(tracks) < 2:   # a camera that will not send one track by itself
                        writer.write(f"RTSP/1.0 455 Method Not Valid in This State\r\nCSeq: {seq}\r\n\r\n".encode())
                        continue
                    jobs = [asyncio.create_task(getattr(self, "_" + t)(writer, ch)) for t, ch in tracks.items()]
                writer.write(f"RTSP/1.0 200 OK\r\nCSeq: {seq}\r\n{extra}\r\n{body}".encode())
                if verb == "TEARDOWN":
                    return
        except (asyncio.IncompleteReadError, ConnectionError):
            pass
        finally:
            self.open -= 1
            for j in jobs:
                j.cancel()
            writer.close()

    def _write(self, writer, channel: int, kind: str, packet: bytes) -> None:
        self.sent[kind] += len(packet)
        writer.write(struct.pack("!cBH", b"$", channel, len(packet)) + packet)

    async def _audio(self, writer, channel: int):
        n, start = 0, asyncio.get_running_loop().time()
        while self.sound is not None:
            at = n * STEP % RATE
            self._write(writer, channel, "audio", rtp(0, n, n * STEP, self.sound[at:at + STEP], n == 0))
            await writer.drain()
            n += 1
            await asyncio.sleep(max(0, start + n * STEP / RATE - asyncio.get_running_loop().time()))

    async def _video(self, writer, channel: int):
        seq, i, start = 0, 0, asyncio.get_running_loop().time()
        while self.video:
            units, stamp = self.video[i % len(self.video)], i * 90000 // self.fps
            for k, u in enumerate(units):
                done = k == len(units) - 1
                if len(u) <= 1300:
                    self._write(writer, channel, "video", rtp(96, seq, stamp, u, done))
                    seq += 1
                    continue
                body = u[1:]
                for at in range(0, len(body), 1300):   # a big unit goes out in pieces (FU-A)
                    end = at + 1300 >= len(body)
                    head = bytes([u[0] & 0xE0 | 28, (0x80 if at == 0 else 0) | (0x40 if end else 0) | u[0] & 31])
                    self._write(writer, channel, "video", rtp(96, seq, stamp, head + body[at:at + 1300], done and end))
                    seq += 1
            await writer.drain()
            i += 1
            await asyncio.sleep(max(0, start + i / self.fps - asyncio.get_running_loop().time()))
