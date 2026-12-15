"""Made-up sleep sounds, written as plain WAV files with the standard library only.
One minute is made once, its ends are blended so it loops without a click, then it is repeated into a long file.
Rain and ocean are simple imitations (filtered noise); they do not sound like recordings."""
import array
import math
import os
import random
import tempfile

RATE = 16000
BLOCK_S = 60        # seconds made fresh
REPEATS = 10        # the file is the block repeated, so a speaker loops rarely
FADE_S = 2          # seconds blended at the seam
SOUNDS = {"white": "White noise", "pink": "Pink noise", "brown": "Brown noise", "fan": "Fan hum", "ocean": "Ocean waves", "rain": "Rain", "heartbeat": "Heartbeat"}


def _white(n, rnd):
    return [rnd.gauss(0, 1) for _ in range(n)]


def _pink(n, rnd):
    b0 = b1 = b2 = b3 = b4 = b5 = b6 = 0.0
    out = []
    for w in _white(n, rnd):   # Paul Kellet's pink-noise filter
        b0 = 0.99886 * b0 + w * 0.0555179; b1 = 0.99332 * b1 + w * 0.0750759; b2 = 0.96900 * b2 + w * 0.1538520
        b3 = 0.86650 * b3 + w * 0.3104856; b4 = 0.55000 * b4 + w * 0.5329522; b5 = -0.7616 * b5 - w * 0.0168980
        out.append(b0 + b1 + b2 + b3 + b4 + b5 + b6 + w * 0.5362); b6 = w * 0.115926
    return out


def _lowpass(xs, k):
    y, out = 0.0, []
    for x in xs:
        y += k * (x - y)
        out.append(y)
    return out


def _brown(n, rnd):
    y, out = 0.0, []
    for w in _white(n, rnd):
        y = (y + 0.02 * w) / 1.02
        out.append(y)
    return out


def _fan(n, rnd):
    low = _lowpass(_white(n, rnd), 0.2)   # a steady motor-and-blade rumble with hum on top, so it sounds tonal, unlike plain noise
    return [x + 0.5 * math.sin(2 * math.pi * 100 * i / RATE) + 0.25 * math.sin(2 * math.pi * 200 * i / RATE) for i, x in enumerate(low)]


def _ocean(n, rnd):
    wash = _lowpass(_white(n, rnd), 0.3)
    wave = BLOCK_S / 8   # a wave every 7.5 seconds, a whole number of times in the block
    return [x * (0.1 + 0.9 * (0.5 + 0.5 * math.sin(2 * math.pi * wave * i / n - 1.2)) ** 2) for i, x in enumerate(wash)]   # swells from almost silent to loud


def _rain(n, rnd):
    wh = _white(n, rnd)
    hiss = [a - b for a, b in zip(_lowpass(wh, 0.5), _lowpass(wh, 0.06))]   # a softer, middle band: not as bright as white noise
    drops = [0.0] * (n + 200)
    for _ in range(int(n / RATE * 150)):   # about 150 drops a second, each a short ringing tick of its own pitch
        p, amp, freq = rnd.randrange(n), rnd.uniform(0.5, 4), rnd.uniform(1500, 5000)
        for k in range(100):
            drops[p + k] += amp * math.sin(2 * math.pi * freq * k / RATE) * math.exp(-k / 12)
    return [0.5 * h + d for h, d in zip(hiss, drops)]


def _beat(n, rnd):
    period = RATE * 8 // 10   # 75 beats a minute
    soft = _lowpass(_brown(n, rnd), 0.05)
    out = []
    for i in range(n):
        t = (i % period) / RATE
        thump = math.sin(2 * math.pi * 55 * t) * math.exp(-t * 28) + 0.7 * (math.sin(2 * math.pi * 48 * (t - 0.28)) * math.exp(-(t - 0.28) * 32) if t > 0.28 else 0)
        out.append(soft[i] * 8 + 1.4 * thump)
    return out


MAKERS = {"white": _white, "pink": _pink, "brown": _brown, "fan": _fan, "ocean": _ocean, "rain": _rain, "heartbeat": _beat}


def seam(xs: list, f: int) -> list:
    """Blend the last f samples into the first f so the sound loops without a click. Returns len(xs) - f samples."""
    n = len(xs) - f
    out = xs[:n]
    for i in range(f):
        a = i / f
        out[i] = xs[i] * math.sin(a * math.pi / 2) + xs[n + i] * math.cos(a * math.pi / 2)
    return out


def to_pcm(xs: list) -> array.array:
    """16-bit samples at about -16 dB of full scale (lower if a peak would clip): the speaker volume does the rest."""
    n = len(xs)
    mean = sum(xs) / n
    rms = math.sqrt(sum((x - mean) ** 2 for x in xs) / n) or 1.0
    scale = min(0.15 * 32767 / rms, 0.95 * 32767 / (max(abs(x - mean) for x in xs) or 1.0))
    return array.array("h", (max(-32767, min(32767, int((x - mean) * scale))) for x in xs))


def block(name: str, seed: int = 1) -> array.array:
    """One minute of 16-bit samples that loops without a click."""
    n, f = BLOCK_S * RATE, FADE_S * RATE
    xs = MAKERS[name](n + f, random.Random(seed))
    return to_pcm(xs[:n] if name == "heartbeat" else seam(xs, f))   # the heartbeat already repeats every 0.8 s and the block is whole beats


def wav_header(samples: int, rate: int = RATE) -> bytes:
    data = samples * 2
    return b"RIFF" + (36 + data).to_bytes(4, "little") + b"WAVEfmt " + (16).to_bytes(4, "little") + (1).to_bytes(2, "little") + (1).to_bytes(2, "little") \
        + rate.to_bytes(4, "little") + (rate * 2).to_bytes(4, "little") + (2).to_bytes(2, "little") + (16).to_bytes(2, "little") + b"data" + data.to_bytes(4, "little")


def write_samples(samples: array.array, path: str, rate: int = RATE, repeats: int | None = None) -> None:
    """Save the samples repeated into one long mono WAV (written whole, then moved, so a half file is never served)."""
    repeats = repeats or REPEATS
    if os.sys.byteorder == "big":
        samples.byteswap()
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path) or ".", suffix=".part")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(wav_header(len(samples) * repeats, rate))
            for _ in range(repeats):
                f.write(samples.tobytes())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def write(name: str, path: str) -> None:
    if name not in MAKERS:
        raise ValueError("Unknown sound")
    write_samples(block(name), path)
