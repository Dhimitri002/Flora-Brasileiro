"""Canal de atualização automática, assinado.

Fluxo:
  Desenvolvedor (você): página "Desenvolvedor" -> gera pacote -> assina com a CHAVE PRIVADA (fica só no seu PC) -> guarda em data/releases/.
  O coletor (túnel Cloudflare) serve esses arquivos só para quem tem a chave do convite.
  Amigo: a Flora dele consulta o canal, baixa, CONFERE a assinatura com a chave pública gravada no convite e só então aplica
         (com backup e rollback automáticos do updater). Se a atualização for obrigatória, o app fica bloqueado até aplicar.
Sem a chave privada ninguém consegue publicar uma atualização que as Floras aceitem, nem com acesso ao túnel.
"""
from __future__ import annotations

import base64
import hashlib
import json
import re
import subprocess
import sys
import threading
import time
import urllib.request

from . import updater
from pathlib import Path

from .config import DATA, cfg

ROOT = Path(__file__).resolve().parents[1]   # pasta do código (onde ficam flora/ e scripts/)

DEV_DIR = DATA / "dev"
REL_DIR = DATA / "releases"
KEY_FILE = DEV_DIR / "release_ed25519.key"
_VER = re.compile(r"^\d+(?:\.\d+){1,3}$")
state = {"checked": 0.0, "latest": None, "status": "idle", "error": "", "required_pending": False, "applying": False, "applied": None}
_thread: dict = {"t": None, "stop": threading.Event()}


# ----------------------------------------------------------------------------- assinatura
def _nacl():
    try:
        import nacl.signing
        return nacl.signing
    except ImportError as e:
        raise RuntimeError("Falta o pacote PyNaCl (pip install PyNaCl).") from e


def message(version: str, sha256: str, required: bool) -> bytes:
    return f"flora-release|{version}|{sha256}|{int(required)}".encode()


def ensure_keys() -> str:
    """Cria o par de chaves do desenvolvedor (uma vez). Devolve a chave PÚBLICA em base64."""
    sg = _nacl()
    DEV_DIR.mkdir(parents=True, exist_ok=True)
    if not KEY_FILE.exists():
        KEY_FILE.write_text(base64.b64encode(bytes(sg.SigningKey.generate())).decode())
        try:
            KEY_FILE.chmod(0o600)
        except OSError:
            pass
    return public_key()


def public_key() -> str:
    if not KEY_FILE.exists():
        return ""
    sk = _nacl().SigningKey(base64.b64decode(KEY_FILE.read_text().strip()))
    return base64.b64encode(bytes(sk.verify_key)).decode()


def sign(version: str, sha256: str, required: bool) -> str:
    sk = _nacl().SigningKey(base64.b64decode(KEY_FILE.read_text().strip()))
    return base64.b64encode(sk.sign(message(version, sha256, required)).signature).decode()


def verify(pub_b64: str, version: str, sha256: str, required: bool, sig_b64: str) -> bool:
    try:
        _nacl().VerifyKey(base64.b64decode(pub_b64)).verify(message(version, sha256, required), base64.b64decode(sig_b64))
        return True
    except Exception:  # noqa: BLE001
        return False


# ----------------------------------------------------------------------------- lado do desenvolvedor
def bump_version(version: str) -> None:
    p = ROOT / "flora" / "__init__.py"
    t = p.read_text(encoding="utf-8")
    p.write_text(re.sub(r'__version__\s*=\s*"[^"]*"', f'__version__ = "{version}"', t, count=1), encoding="utf-8")


def build_and_publish(version: str, name: str, notes: list[str], required: bool, min_version: str = "", pip: list[str] | None = None) -> dict:
    if not _VER.match(version):
        raise ValueError("versão inválida (use algo como 1.5.1)")
    if updater.vtuple(version) <= updater.vtuple(_current()):
        # permite republicar a mesma versão só se ela ainda não existe; versão menor que a atual nunca
        if updater.vtuple(version) < updater.vtuple(_current()):
            raise ValueError(f"a versão deve ser ≥ a atual ({_current()})")
    ensure_keys()
    bump_version(version)
    tmp = DEV_DIR / "build"
    tmp.mkdir(parents=True, exist_ok=True)
    cmd = [sys.executable, str(ROOT / "scripts" / "make_update.py"), "--version", version, "--name", name or f"Flora {version}", "--out", str(tmp)]
    for n in notes:
        cmd += ["--note", n]
    for p in pip or []:
        cmd += ["--pip", p]
    if min_version:
        cmd += ["--min-version", min_version]
    r = subprocess.run(cmd, capture_output=True, text=True, cwd=str(ROOT), timeout=180)
    if r.returncode != 0:
        raise RuntimeError("Falha ao montar o pacote: " + (r.stderr or r.stdout)[-300:])
    data = (tmp / f"flora-update-{version}.zip").read_bytes()
    return publish(data, version, required, notes, name)


def publish(data: bytes, version: str, required: bool, notes: list[str] | None = None, name: str = "") -> dict:
    info = updater.inspect(data)               # valida o zip e os caminhos
    if info["version"] != version:
        raise ValueError(f"o pacote é da versão {info['version']}, não {version}")
    ensure_keys()
    sha = hashlib.sha256(data).hexdigest()
    d = REL_DIR / version
    d.mkdir(parents=True, exist_ok=True)
    (d / "package.zip").write_bytes(data)
    rel = {"version": version, "name": name or info["name"], "notes": notes or info["notes"], "sha256": sha, "size": len(data), "required": bool(required),
           "sig": sign(version, sha, bool(required)), "published": time.time(), "min_version": info.get("min_version", "")}
    (d / "release.json").write_text(json.dumps(rel, ensure_ascii=False, indent=1), encoding="utf-8")
    return rel


def _current() -> str:
    from . import __version__
    return __version__


def list_releases() -> list[dict]:
    out = []
    for f in sorted(REL_DIR.glob("*/release.json")) if REL_DIR.exists() else []:
        try:
            out.append(json.loads(f.read_text(encoding="utf-8")))
        except ValueError:
            pass
    return sorted(out, key=lambda r: updater.vtuple(r["version"]), reverse=True)


def latest_release() -> dict | None:
    rs = list_releases()
    return rs[0] if rs else None


def unpublish(version: str) -> None:
    import shutil
    if _VER.match(version):
        shutil.rmtree(REL_DIR / version, ignore_errors=True)


# ----------------------------------------------------------------------------- lado do usuário
def paired() -> bool:
    return bool(cfg.get("telemetry.endpoint") and cfg.get("telemetry.key") and cfg.get("telemetry.pubkey") and cfg.get("telemetry.updates", True))


def _get(path: str, timeout: int = 20) -> bytes:
    req = urllib.request.Request(cfg.get("telemetry.endpoint").rstrip("/") + path, headers={"X-Flora-Key": cfg.get("telemetry.key"), "User-Agent": "Flora-update"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read(300 * 1024 * 1024)


def check() -> dict:
    """Consulta o canal. Atualiza `state`. Não aplica nada."""
    if not paired():
        state.update(status="idle", latest=None, required_pending=False)
        return state
    try:
        rel = json.loads(_get("/update/latest"))
    except Exception as e:  # noqa: BLE001
        state.update(checked=time.time(), error=f"canal indisponível ({type(e).__name__})", status="offline")
        return state            # falhou -> nunca bloqueia o uso
    state["checked"] = time.time()
    state["error"] = ""
    if not rel or "version" not in rel:
        state.update(status="current", latest=None, required_pending=False)
        return state
    ok = verify(cfg.get("telemetry.pubkey"), rel["version"], rel.get("sha256", ""), bool(rel.get("required")), rel.get("sig", ""))
    if not ok:
        state.update(status="bad_signature", error="Atualização com assinatura inválida: ignorada.", latest=None, required_pending=False)
        return state
    newer = updater.vtuple(rel["version"]) > updater.vtuple(_current())
    state.update(latest=rel if newer else None, status="available" if newer else "current",
                 required_pending=bool(newer and rel.get("required")))
    return state


def apply_latest() -> dict:
    """Baixa, confere (sha256 + assinatura) e aplica a atualização do canal. Reinicia a Flora ao final."""
    if state["applying"]:
        return state
    state.update(applying=True, error="")
    try:
        check()
        rel = state["latest"]
        if not rel:
            state["status"] = "current"
            return state
        state["status"] = "downloading"
        data = _get(f"/update/pkg/{rel['version']}", timeout=300)
        if hashlib.sha256(data).hexdigest() != rel["sha256"]:
            raise RuntimeError("download corrompido (sha256 não confere)")
        if not verify(cfg.get("telemetry.pubkey"), rel["version"], rel["sha256"], bool(rel.get("required")), rel["sig"]):
            raise RuntimeError("assinatura inválida")
        state["status"] = "applying"
        res = updater.apply(data, source="canal")
        state.update(status="applied", applied=res, required_pending=False, latest=None)
        if res.get("restart", True):
            threading.Timer(2.0, updater.restart).start()
        return state
    except Exception as e:  # noqa: BLE001
        state.update(status="error", error=str(e)[:300], required_pending=False)     # erro nunca trava o usuário fora do app
        return state
    finally:
        state["applying"] = False


def _loop(app) -> None:
    time.sleep(8)
    while not _thread["stop"].is_set():
        try:
            if paired():
                check()
                if state["required_pending"] and not state["applying"]:
                    apply_latest()
        except Exception:  # noqa: BLE001
            pass
        _thread["stop"].wait(20 * 60)


def start(app) -> None:
    if _thread["t"] and _thread["t"].is_alive():
        return
    _thread["stop"].clear()
    t = threading.Thread(target=_loop, args=(app,), daemon=True, name="flora-release")
    _thread["t"] = t
    t.start()
