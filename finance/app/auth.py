"""Password login with a long-lived signed cookie.

Requests that come through Home Assistant's own sidebar (ingress) are already
logged in to Home Assistant, so they skip the app password.
"""
import hashlib
import hmac
import os
import secrets
import time

from . import db

COOKIE = "fin_session"
SESSION_DAYS = 90
INGRESS_PROXY = "172.30.32.2"

_failures: dict[str, list[float]] = {}


def _secret() -> bytes:
    s = db.get_setting("session_secret")
    if not s:
        s = secrets.token_hex(32)
        db.set_setting("session_secret", s)
    return bytes.fromhex(s)


def has_password() -> bool:
    return bool(db.get_setting("password_hash"))


def set_password(pw: str):
    salt = os.urandom(16)
    h = hashlib.pbkdf2_hmac("sha256", pw.encode(), salt, 240_000)
    db.set_setting("password_hash", f"{salt.hex()}:{h.hex()}")
    # changing the password signs out every other device
    db.set_setting("session_secret", secrets.token_hex(32))


def check_password(pw: str) -> bool:
    stored = db.get_setting("password_hash")
    if not stored:
        return False
    salt, h = stored.split(":")
    test = hashlib.pbkdf2_hmac("sha256", pw.encode(), bytes.fromhex(salt), 240_000)
    return hmac.compare_digest(test.hex(), h)


def make_token() -> str:
    exp = str(int(time.time()) + SESSION_DAYS * 86400)
    sig = hmac.new(_secret(), exp.encode(), hashlib.sha256).hexdigest()
    return f"{exp}.{sig}"


def valid_token(tok: str | None) -> bool:
    if not tok or "." not in tok:
        return False
    exp, sig = tok.split(".", 1)
    good = hmac.new(_secret(), exp.encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(sig, good) and exp.isdigit() and int(exp) > time.time()


def throttled(ip: str) -> bool:
    now = time.time()
    recent = [t for t in _failures.get(ip, []) if now - t < 900]
    _failures[ip] = recent
    return len(recent) >= 8


def record_failure(ip: str):
    _failures.setdefault(ip, []).append(time.time())
