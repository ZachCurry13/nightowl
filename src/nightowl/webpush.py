"""Web Push: phones and browsers get short messages through their own push service. VAPID (RFC 8292) identifies this server;
messages are encrypted for each phone (RFC 8291, aes128gcm). Needs https. The server's key is made on first use, kept in the
config folder, and never leaves it."""
import base64
import hmac
import json
import os
import time
from hashlib import sha256
from urllib.parse import urlsplit

import aiohttp
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

SUBJECT = "https://github.com/ZachCurry13/nightowl"   # the contact URL the push services ask for; no personal details
# Subscriptions may only point at the browsers' own push services, so a stolen login cannot make this server call anywhere else.
ALLOWED = ("fcm.googleapis.com", "updates.push.services.mozilla.com", "push.apple.com", "notify.windows.com", "push.services.mozilla.com")
RECORD = 4096
MAX_PAYLOAD = 3000


def b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def allowed_endpoint(url: str) -> bool:
    parts = urlsplit(str(url))
    host = parts.hostname or ""
    return parts.scheme == "https" and not parts.username and any(host == h or host.endswith("." + h) for h in ALLOWED)


def load_or_make_key(config_dir: str) -> ec.EllipticCurvePrivateKey:
    path = os.path.join(config_dir, "vapid.pem")
    if os.path.exists(path):
        with open(path, "rb") as f:
            return serialization.load_pem_private_key(f.read(), None)   # a damaged file raises: never overwritten
    key = ec.generate_private_key(ec.SECP256R1())
    pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(pem)
    return key


def public_bytes(key) -> bytes:
    return key.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)


def vapid_header(key, endpoint: str, now: float | None = None) -> str:
    parts = urlsplit(endpoint)
    claims = {"aud": f"{parts.scheme}://{parts.netloc}", "exp": int((time.time() if now is None else now) + 12 * 3600), "sub": SUBJECT}
    signing = b64(json.dumps({"typ": "JWT", "alg": "ES256"}).encode()) + "." + b64(json.dumps(claims).encode())
    r, s = decode_dss_signature(key.sign(signing.encode(), ec.ECDSA(hashes.SHA256())))
    return f"vapid t={signing}.{b64(r.to_bytes(32, 'big') + s.to_bytes(32, 'big'))}, k={b64(public_bytes(key))}"


def _hkdf(salt: bytes, ikm: bytes, info: bytes, n: int) -> bytes:
    prk = hmac.new(salt, ikm, sha256).digest()
    return hmac.new(prk, info + b"\x01", sha256).digest()[:n]   # one block is enough for 32 bytes or less


def encrypt(payload: bytes, ua_public: bytes, auth: bytes, as_key=None, salt: bytes | None = None) -> bytes:
    """RFC 8291: the body to send to the push service. as_key and salt are for tests; normally fresh random ones."""
    if len(payload) > MAX_PAYLOAD:
        raise ValueError("message too long")
    as_key = as_key or ec.generate_private_key(ec.SECP256R1())
    salt = salt or os.urandom(16)
    as_public = public_bytes(as_key)
    secret = as_key.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), ua_public))
    ikm = _hkdf(auth, secret, b"WebPush: info\x00" + ua_public + as_public, 32)
    cek, nonce = _hkdf(salt, ikm, b"Content-Encoding: aes128gcm\x00", 16), _hkdf(salt, ikm, b"Content-Encoding: nonce\x00", 12)
    body = AESGCM(cek).encrypt(nonce, payload + b"\x02", None)     # 0x02 marks the last record
    return salt + RECORD.to_bytes(4, "big") + bytes([len(as_public)]) + as_public + body


def decrypt(blob: bytes, ua_key, auth: bytes) -> bytes:
    """The phone's side, used by the tests to prove a round trip."""
    salt, idlen = blob[:16], blob[20]
    as_public, body = blob[21:21 + idlen], blob[21 + idlen:]
    ua_public = public_bytes(ua_key)
    secret = ua_key.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), as_public))
    ikm = _hkdf(auth, secret, b"WebPush: info\x00" + ua_public + as_public, 32)
    plain = AESGCM(_hkdf(salt, ikm, b"Content-Encoding: aes128gcm\x00", 16)).decrypt(_hkdf(salt, ikm, b"Content-Encoding: nonce\x00", 12), body, None)
    return plain.rstrip(b"\x00")[:-1] if plain.endswith(b"\x02") else plain


async def send(key, sub: dict, message: dict, urgent: bool = False, ttl: int = 3600) -> int:
    """Send one message; returns the HTTP status (404 or 410 means the phone unsubscribed).
    urgent wakes a phone that is lying idle: a normal message may be held back until someone picks the phone up. After ttl seconds an undelivered message is dropped."""
    if not allowed_endpoint(sub["endpoint"]):
        raise ValueError("not a browser push service")
    body = encrypt(json.dumps(message).encode(), unb64(sub["p256dh"]), unb64(sub["auth"]))
    headers = {"Authorization": vapid_header(key, sub["endpoint"]), "Content-Encoding": "aes128gcm", "Content-Type": "application/octet-stream", "TTL": str(ttl), "Urgency": "high" if urgent else "normal"}
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as s, s.post(sub["endpoint"], data=body, headers=headers) as r:
        await r.content.read(1024)
        return r.status
