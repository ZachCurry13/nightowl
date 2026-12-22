"""Crying detection: scores a few seconds of the camera's sound with YAMNet (a small sound classifier that runs on this computer; the sound is never saved or sent anywhere).
Needs onnxruntime and numpy; without them (or the model file) it is simply unavailable. The score is the model's own output, not a probability. How well it does was measured on recordings, not in a real nursery (see camcry.LIMIT)."""
import hashlib
import os
import threading

MODEL = os.path.join(os.path.dirname(__file__), "models", "yamnet.fp16.onnx")
SHA256 = "0a1f3b050ebfdfa651e78fb12714c3c1fe750ceebd58529818a1ddddec515688"
CLASSES = (19, 20)   # "Crying, sobbing" and "Baby cry, infant cry"
RATE, WIN, HOP, PATCH, PATCH_HOP, MELS = 16000, 400, 160, 96, 48, 64
_lock, _session, _np = threading.Lock(), None, None


def _load():
    """The model session, made once (None if the packages or the file are missing, or the file is not the expected one)."""
    global _session, _np
    with _lock:
        if _session is None:
            try:
                import numpy as np
                import onnxruntime as ort
                with open(MODEL, "rb") as f:
                    data = f.read()
                if hashlib.sha256(data).hexdigest() != SHA256:
                    return None
                opts = ort.SessionOptions()
                opts.intra_op_num_threads = 1   # a NAS has other work to do
                _session, _np = ort.InferenceSession(data, opts, providers=["CPUExecutionProvider"]), np
            except Exception:  # noqa: BLE001
                return None
    return _session


def available() -> bool:
    try:
        import importlib.util as u
        return bool(u.find_spec("onnxruntime") and u.find_spec("numpy") and os.path.exists(MODEL))
    except Exception:  # noqa: BLE001
        return False


def _mel_matrix(np):
    """The same 64 HTK mel bands from 125 to 7500 Hz over 257 FFT bins as TensorFlow's linear_to_mel_weight_matrix (its first bin is left out)."""
    mel = lambda f: 1127.0 * np.log1p(f / 700.0)  # noqa: E731
    bins = mel(np.linspace(0, RATE / 2, 257)[1:])
    edges = np.linspace(mel(125.0), mel(7500.0), MELS + 2)
    lo, mid, hi = edges[:-2, None], edges[1:-1, None], edges[2:, None]
    w = np.maximum(0.0, np.minimum((bins[None] - lo) / (mid - lo), (hi - bins[None]) / (hi - mid))).T
    return np.vstack([np.zeros((1, MELS)), w])


def patches(pcm: bytes):
    """Log-mel patches [n, 96, 64] for 16 kHz mono 16-bit sound, computed as YAMNet's own features.py does."""
    if _load() is None:
        return None
    np = _np
    x = np.frombuffer(pcm[: len(pcm) // 2 * 2], dtype="<i2").astype(np.float32) / 32768.0
    step = PATCH_HOP * HOP
    x = np.pad(x, (0, 15600 + -(-max(0, len(x) - 15600) // step) * step - len(x)))   # silence at the end, so the last moments of a clip are scored too
    n = 1 + (len(x) - WIN) // HOP
    frames = np.lib.stride_tricks.sliding_window_view(x, WIN)[::HOP][:n] * np.hanning(WIN + 1)[:-1]   # periodic Hann
    mel = np.abs(np.fft.rfft(frames, 512)) @ _mel_matrix(np)
    logmel = np.log(mel + 0.001).astype(np.float32)
    count = 1 + (n - PATCH) // PATCH_HOP
    return np.stack([logmel[i * PATCH_HOP: i * PATCH_HOP + PATCH] for i in range(count)]) if count > 0 else None


def scores(pcm: bytes):
    """The model's scores [n, 521] for the sound, or None when it cannot run."""
    p = patches(pcm)
    return None if p is None else _session.run(None, {"patches": p})[0]


def score(pcm: bytes) -> float | None:
    """0 to 1: the highest crying score of any moment in the clip (None when the model cannot run)."""
    s = scores(pcm)
    return None if s is None else float(s[:, list(CLASSES)].max())
