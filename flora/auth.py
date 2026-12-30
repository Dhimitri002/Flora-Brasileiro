"""Login diário: a senha é pedida uma vez por dia (a sessão vale até a hora de virada, padrão 04:00)."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from .config import DATA, atomic_write, cfg, get_tz, read_json

FILE = DATA / "auth.json"
COOKIE = "flora_s"
_fails: dict[str, list] = {}      # ip -> [contagem, bloqueado_até]


def _load() -> dict:
    r = read_json(FILE, None)
    return r if isinstance(r, dict) else {}


def _save(d: dict) -> None:
    atomic_write(FILE, json.dumps(d), backup=False)
    try:
        os.chmod(FILE, 0o600)
    except OSError:
        pass


def enabled() -> bool:
    return bool(_load().get("hash"))


def _kdf(pw: str, salt: bytes, iters: int) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", pw.encode("utf-8"), salt, iters, dklen=32)


def set_password(pw: str) -> None:
    if len(pw) < 4:
        raise ValueError("a senha precisa ter pelo menos 4 caracteres")
    d = _load()
    salt = secrets.token_bytes(16)
    iters = 240_000
    d.update(hash=base64.b64encode(_kdf(pw, salt, iters)).decode(), salt=base64.b64encode(salt).decode(), iters=iters,
             secret=base64.b64encode(secrets.token_bytes(32)).decode(), changed=time.time())   # novo segredo = derruba todas as sessões antigas
    _save(d)


def remove_password() -> None:
    FILE.unlink(missing_ok=True)


def verify(pw: str) -> bool:
    d = _load()
    if not d.get("hash"):
        return False
    got = _kdf(pw, base64.b64decode(d["salt"]), int(d["iters"]))
    return hmac.compare_digest(got, base64.b64decode(d["hash"]))


def _expiry() -> float:
    """Próxima virada do dia (hora configurável) no fuso do usuário."""
    tz = get_tz()
    hour = int(cfg.get("login.reset_hour", 4))
    now = datetime.now(tz)
    nxt = now.replace(hour=hour, minute=0, second=0, microsecond=0)
    if nxt <= now:
        nxt += timedelta(days=1)
    return nxt.timestamp()


def make_cookie() -> tuple[str, int]:
    d = _load()
    exp = int(_expiry())
    msg = f"{exp}.{secrets.token_hex(6)}"
    sig = hmac.new(base64.b64decode(d["secret"]), msg.encode(), hashlib.sha256).hexdigest()[:40]
    return f"{msg}.{sig}", max(60, exp - int(time.time()))


def valid_cookie(val: str | None) -> bool:
    d = _load()
    if not d.get("secret"):
        return True               # sem senha configurada: sem login
    if not val or val.count(".") != 2:
        return False
    exp, nonce, sig = val.split(".")
    good = hmac.new(base64.b64decode(d["secret"]), f"{exp}.{nonce}".encode(), hashlib.sha256).hexdigest()[:40]
    try:
        return hmac.compare_digest(sig, good) and float(exp) > time.time()
    except ValueError:
        return False


def throttle(ip: str) -> int:
    """Segundos de bloqueio restantes para este IP (0 = pode tentar)."""
    f = _fails.get(ip)
    return max(0, int(f[1] - time.time())) if f else 0


def fail(ip: str) -> None:
    f = _fails.setdefault(ip, [0, 0.0])
    f[0] += 1
    if f[0] >= 5:
        f[1] = time.time() + min(900, 30 * 2 ** (f[0] - 5))


def ok(ip: str) -> None:
    _fails.pop(ip, None)
