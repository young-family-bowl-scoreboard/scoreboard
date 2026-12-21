"""Encryption helpers shared by seal_picks.py and build.py.

picks.enc  : AES-256-GCM with a random 32-byte key (PICKS_KEY). Only the GitHub Action
             and the person who runs seal_picks.py have that key.
data.enc   : AES-256-GCM with a key derived from the family password (SITE_PASSWORD)
             using PBKDF2-SHA256. The page decrypts it in the browser with WebCrypto.
"""
import base64, hashlib, json, os
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

ITER = 600_000
b64 = lambda b: base64.b64encode(b).decode()
unb64 = base64.b64decode


def new_key() -> str:
    return b64(os.urandom(32))


def seal_key(key_b64: str, obj) -> dict:
    iv = os.urandom(12)
    ct = AESGCM(unb64(key_b64)).encrypt(iv, json.dumps(obj, ensure_ascii=False).encode(), None)
    return {"v": 1, "alg": "A256GCM", "iv": b64(iv), "ct": b64(ct)}


def open_key(key_b64: str, box: dict):
    return json.loads(AESGCM(unb64(key_b64)).decrypt(unb64(box["iv"]), unb64(box["ct"]), None))


def derive(password: str, salt: bytes, iterations: int = ITER) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, iterations, 32)


def seal_derived(key: bytes, salt: bytes, obj, iterations: int = ITER) -> dict:
    iv = os.urandom(12)
    ct = AESGCM(key).encrypt(iv, json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode(), None)
    return {"v": 1, "kdf": "PBKDF2-SHA256", "iter": iterations, "salt": b64(salt), "iv": b64(iv), "ct": b64(ct)}


def open_derived(key: bytes, box: dict):
    return json.loads(AESGCM(key).decrypt(unb64(box["iv"]), unb64(box["ct"]), None))
