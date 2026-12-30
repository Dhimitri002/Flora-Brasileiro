"""Segurança dos arquivos da Flora: permissões restritas, verificação de integridade do código e cabeçalhos HTTP."""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from . import __version__
from .config import DATA, ENV_FILE, ROOT, atomic_write

CODE = Path(__file__).resolve().parent
MANIFEST = DATA / "integrity.json"
SENSITIVE = ["auth.json", "people.json", "persona.json", "flora.db", "config.json", "vts_token.json", "personas_salvas.json", "game_diary.json"]
_status: dict = {"perms": "", "integrity": "", "changed": [], "checked": 0}


def lock_down() -> str:
    """Só o seu usuário lê data/ e .env. Windows: icacls; Linux/macOS: chmod."""
    try:
        DATA.mkdir(exist_ok=True)
        if sys.platform == "win32":
            user = os.environ.get("USERNAME", "")
            if user:
                for p in (DATA, ENV_FILE, ROOT / ".env.bak"):
                    if p.exists():
                        args = ["icacls", str(p), "/inheritance:r", "/grant:r", f"{user}:(OI)(CI)F" if p.is_dir() else f"{user}:F"]
                        subprocess.run(args, capture_output=True, timeout=30, creationflags=0x08000000)
                _status["perms"] = "ok: acesso só do seu usuário (icacls)"
        else:
            os.chmod(DATA, 0o700)
            for p in list(DATA.glob("*")) + [ENV_FILE, ROOT / ".env.bak"]:
                if p.exists() and p.is_file():
                    os.chmod(p, 0o600)
            for sub in ("dev", "backups"):
                if (DATA / sub).exists():
                    os.chmod(DATA / sub, 0o700)
            _status["perms"] = "ok: permissões 700/600"
    except Exception as e:  # noqa: BLE001
        _status["perms"] = f"falhou: {e}"
    return _status["perms"]


def _files():
    for ext in ("*.py", "*.js", "*.html", "*.css"):
        for p in CODE.rglob(ext):
            if "__pycache__" not in p.parts:
                yield p


def _hash(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def write_manifest() -> None:
    m = {"version": __version__, "ts": int(time.time()), "files": {str(p.relative_to(CODE)).replace("\\", "/"): _hash(p) for p in _files()}}
    atomic_write(MANIFEST, json.dumps(m), backup=False)


def verify() -> dict:
    """Compara o código com o que foi instalado. Versão nova = refaz a referência (atualização legítima)."""
    try:
        if not MANIFEST.exists():
            write_manifest()
            _status.update(integrity="referência criada", changed=[], checked=0)
            return status()
        m = json.loads(MANIFEST.read_text(encoding="utf-8"))
        if m.get("version") != __version__:
            write_manifest()
            _status.update(integrity="referência atualizada para a versão " + __version__, changed=[], checked=0)
            return status()
        cur = {str(p.relative_to(CODE)).replace("\\", "/"): _hash(p) for p in _files()}
        old = m.get("files", {})
        changed = sorted([k for k in cur if k in old and cur[k] != old[k]] + [f"novo: {k}" for k in cur if k not in old] + [f"sumiu: {k}" for k in old if k not in cur])
        _status.update(changed=changed[:30], checked=len(cur), integrity="ok" if not changed else f"{len(changed)} arquivo(s) diferente(s) do instalado")
    except Exception as e:  # noqa: BLE001
        _status["integrity"] = f"não verificado: {e}"
    return status()


def status() -> dict:
    return dict(_status, version=__version__)


HEADERS = {"X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer", "X-Frame-Options": "SAMEORIGIN",
           "Permissions-Policy": "geolocation=(), payment=(), usb=()", "Cross-Origin-Opener-Policy": "same-origin"}
