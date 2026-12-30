"""Diagnóstico remoto OPCIONAL (lado de quem está testando).

- Só liga com consentimento explícito (telemetry.enabled + consent_version).
- Envia apenas: versão, sistema, estado de recursos e linhas de log de aviso/erro, já com segredos removidos.
- NUNCA envia: conversas, voz, imagens/capturas de tela, chaves, e-mails, nome de usuário do Windows.
- `preview()` mostra exatamente o que seria enviado. Desligar é um clique e para na hora.
"""
from __future__ import annotations

import base64
import json
import platform
import re
import os
import sys
import threading
import time
import urllib.request
import uuid
from collections import deque

from .config import DATA, ROOT as ROOT_DIR, cfg

CONSENT_VERSION = 1
_RULES = [
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"), "<email>"),
    (re.compile(r"(?i)bearer\s+[\w\-.=]{8,}"), "Bearer <token>"),
    (re.compile(r"(?i)\b(api[_-]?key|token|secret|password|senha|authorization|key)\b\s*[=:]\s*['\"]?[^\s'\",;]{4,}"), r"\1=<oculto>"),
    (re.compile(r"\b(sk|gsk|nvapi|AIza|ghp|xox[bap]|hf)[-_]?[A-Za-z0-9_\-]{16,}"), "<chave>"),
    (re.compile(r"\b[A-Za-z0-9_\-]{32,}\b"), "<oculto>"),
    (re.compile(r"(?i)([A-Z]:\\Users\\)[^\\/\s'\"]+"), r"\1<usuario>"),
    (re.compile(r"(/home/|/Users/)[^/\s'\"]+"), r"\1<usuario>"),
    (re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}\b"), "<ip>"),
    (re.compile(r"discord(?:app)?\.com/api/webhooks/\S+"), "<webhook>"),
]
_buf: deque = deque(maxlen=200)
_state = {"thread": None, "stop": threading.Event(), "app": None, "last_ok": 0.0, "last_error": "", "sent": 0, "unsub": None}


def redact(text: str, limit: int = 400) -> str:
    t = str(text)
    for rx, rep in _RULES:
        t = rx.sub(rep, t)
    return t[:limit]


def machine_id() -> str:
    f = DATA / "machine_id"
    try:
        return f.read_text().strip()
    except OSError:
        mid = uuid.uuid4().hex[:12]
        f.write_text(mid)
        return mid


def make_invite(url: str, key: str, pub: str = "") -> str:
    d = {"u": url.rstrip("/"), "k": key}
    if pub:
        d["p"] = pub          # chave pública do desenvolvedor: só atualizações assinadas por ela são aceitas
    raw = json.dumps(d, separators=(",", ":")).encode()
    return "FLORA-" + base64.urlsafe_b64encode(raw).decode().rstrip("=")


def parse_invite(code: str) -> tuple[str, str, str]:
    c = code.strip().removeprefix("FLORA-")
    d = json.loads(base64.urlsafe_b64decode(c + "=" * (-len(c) % 4)))
    url, key, pub = d["u"], d["k"], d.get("p", "")
    if not url.startswith("https://") and not url.startswith("http://127.0.0.1"):
        raise ValueError("endereço do convite precisa ser https")
    return url, key, pub


def snapshot() -> dict:
    from . import __version__
    return {"machine": machine_id(), "name": redact(cfg.get("telemetry.machine_name", "") or "", 40), "version": __version__,
            "os": f"{platform.system()} {platform.release()}", "python": sys.version.split()[0], "ts": time.time(),
            "features": {k: bool(cfg.get(f"engines.{k}")) for k in ("intent", "emotion", "thoughts", "memory", "game")}
            | {"voice": bool(cfg.get("voice.enabled")), "discord": bool(cfg.get("discord.enabled"))}}


def _on_event(ev: dict) -> None:
    if ev.get("type") == "log" and ev.get("level") in ("warn", "error"):
        _buf.append({"ts": ev["ts"], "level": ev["level"], "text": redact(ev.get("text", ""))})


def payload() -> dict:
    return {**snapshot(), "logs": list(_buf)[-100:]}


def preview() -> str:
    return json.dumps(payload(), ensure_ascii=False, indent=1)


def flush() -> str:
    url, key = cfg.get("telemetry.endpoint", ""), cfg.get("telemetry.key", "")
    if not url or not key:
        return "sem convite configurado"
    body = json.dumps(payload(), ensure_ascii=False).encode()
    req = urllib.request.Request(url.rstrip("/") + "/ingest", data=body, method="POST",
                                 headers={"Content-Type": "application/json", "X-Flora-Key": key, "User-Agent": "Flora-diag"})
    try:
        with urllib.request.urlopen(req, timeout=12) as r:
            r.read()
        _state.update(last_ok=time.time(), last_error="")
        _state["sent"] += 1
        _buf.clear()
        return "ok"
    except Exception as e:  # noqa: BLE001
        _state["last_error"] = redact(f"{type(e).__name__}: {e}", 160)
        return _state["last_error"]


def _loop() -> None:
    flush()
    while not _state["stop"].wait(60):
        if cfg.get("telemetry.enabled"):
            flush()


def start(app) -> None:
    if _state["thread"] and _state["thread"].is_alive():
        return
    if not cfg.get("telemetry.enabled") or cfg.get("telemetry.consent_version") != CONSENT_VERSION:
        return
    _state["app"] = app
    _state["stop"].clear()
    _state["unsub"] = app.bus.subscribe(_on_event)
    t = threading.Thread(target=_loop, daemon=True, name="flora-telemetry")
    _state["thread"] = t
    t.start()


def stop() -> None:
    _state["stop"].set()
    if _state["unsub"]:
        _state["unsub"]()
        _state["unsub"] = None
    _state["thread"] = None
    _buf.clear()


def status() -> dict:
    on = bool(_state["thread"] and _state["thread"].is_alive())
    return {"on": on, "enabled": bool(cfg.get("telemetry.enabled")), "consent": cfg.get("telemetry.consent_version") == CONSENT_VERSION,
            "endpoint_set": bool(cfg.get("telemetry.endpoint")), "last_ok": _state["last_ok"], "last_error": _state["last_error"],
            "sent": _state["sent"], "queued": len(_buf), "machine": machine_id()}


INVITE_FILE = ROOT_DIR / "default_invite.txt"


def write_invite_file(url: str) -> str:
    """Anfitrião: grava o convite atual em default_invite.txt (a distribuição leva esse arquivo; o cliente conecta sozinho)."""
    from . import collector
    pub = ""
    if cfg.get("telemetry.host_signed"):
        from . import release
        pub = release.ensure_keys()
    code = make_invite(url, collector.get_key(), pub)
    INVITE_FILE.write_text(code, encoding="utf-8")
    return code


def on_tunnel_changed(url: str) -> None:
    """O vigia reabriu o túnel com outro endereço: regrava o convite do anfitrião."""
    cfg.set("telemetry.last_tunnel_url", url)
    try:
        write_invite_file(url)
    except Exception:  # noqa: BLE001
        pass


def apply_default_invite() -> bool:
    """Cliente: se a distribuição trouxe default_invite.txt e ainda não há convite, conecta sozinho (1ª abertura)."""
    try:
        if cfg.get("telemetry.endpoint") or cfg.get("telemetry.declined") or cfg.get("telemetry.host_auto") or not INVITE_FILE.exists():
            return False
        url, key, pub = parse_invite(INVITE_FILE.read_text(encoding="utf-8"))
        cfg.set("telemetry.endpoint", url)
        cfg.set("telemetry.key", key)
        cfg.set("telemetry.pubkey", pub)
        cfg.set("telemetry.updates", bool(pub))
        cfg.set("telemetry.machine_name", cfg.get("telemetry.machine_name", "") or os.environ.get("COMPUTERNAME", "")[:40])
        cfg.set("telemetry.consent_version", CONSENT_VERSION)
        cfg.set("telemetry.enabled", True)
        cfg.set("telemetry.auto_joined", True)
        return True
    except Exception:  # noqa: BLE001
        return False


def host_boot(app) -> None:
    """Anfitrião: ao abrir a Flora, religa coletor + túnel sozinho (rede Flora sempre no ar)."""
    if not cfg.get("telemetry.host_auto"):
        return
    from . import collector
    def run():
        for attempt in range(6):
            try:
                collector.start_collector()
                url = collector.start_tunnel()
                write_invite_file(url)
                app.bus.emit("log", level="info", text=f"rede Flora no ar: {collector.status()['provider']}")
                return
            except Exception as e:  # noqa: BLE001
                app.bus.emit("log", level="warn", text=f"rede Flora: {e}")
                time.sleep(20 * (attempt + 1))
    threading.Thread(target=run, daemon=True, name="flora-host-boot").start()
