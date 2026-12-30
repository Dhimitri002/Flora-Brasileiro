"""Coletor mínimo de diagnósticos (lado de quem recebe).

Sobe em 127.0.0.1:8788 e expõe SÓ /health e /ingest. É o único que vai para o túnel da Cloudflare:
o servidor principal da Flora (porta 8787) nunca é exposto.
"""
from __future__ import annotations

import hmac
import json
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time
from collections import defaultdict, deque

import uvicorn
from fastapi import FastAPI, HTTPException, Request

from .config import DATA, cfg

PORT = 8788
WATCH_S = 20
MAX_BODY = 64 * 1024
DIR = DATA / "telemetry"
_srv: dict = {"server": None, "thread": None, "tunnel": None, "url": ""}


def build_app(key: str) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    hits: dict[str, deque] = defaultdict(lambda: deque(maxlen=40))

    @app.get("/health")
    async def health():
        return {"ok": True}

    @app.post("/ingest")
    async def ingest(request: Request):
        if not hmac.compare_digest(request.headers.get("x-flora-key", ""), key):
            raise HTTPException(401)
        raw = await request.body()
        if len(raw) > MAX_BODY:
            raise HTTPException(413)
        try:
            d = json.loads(raw)
            mid = str(d["machine"])
        except Exception:
            raise HTTPException(400)
        if not re.fullmatch(r"[a-f0-9]{6,32}", mid):
            raise HTTPException(400)
        q = hits[mid]
        now = time.time()
        while q and now - q[0] > 60:
            q.popleft()
        if len(q) >= 20:
            raise HTTPException(429)
        q.append(now)
        d["received"] = now
        d["logs"] = [{"ts": l.get("ts"), "level": str(l.get("level"))[:5], "text": str(l.get("text"))[:400]} for l in d.get("logs", [])[:100] if isinstance(l, dict)]
        DIR.mkdir(parents=True, exist_ok=True)
        f = DIR / f"{mid}.jsonl"
        if f.exists() and f.stat().st_size > 5_000_000:
            f.rename(f.with_suffix(f".{int(now)}.old"))
        with f.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(d, ensure_ascii=False) + "\n")
        return {"ok": True}

    @app.get("/update/latest")
    async def update_latest(request: Request):
        if not hmac.compare_digest(request.headers.get("x-flora-key", ""), key):
            raise HTTPException(401)
        from . import release
        return release.latest_release() or {}

    @app.get("/update/pkg/{version}")
    async def update_pkg(version: str, request: Request):
        if not hmac.compare_digest(request.headers.get("x-flora-key", ""), key):
            raise HTTPException(401)
        if not re.fullmatch(r"\d+(?:\.\d+){1,3}", version):
            raise HTTPException(400)
        f = DATA / "releases" / version / "package.zip"
        if not f.exists():
            raise HTTPException(404)
        from fastapi.responses import FileResponse
        return FileResponse(f, media_type="application/zip")

    # site de ajuda público (somente leitura): FAQ, contato, chaves, comandos de voz…
    @app.get("/")
    @app.get("/ajuda")
    async def help_home():
        from fastapi.responses import HTMLResponse
        return HTMLResponse(help_html())

    return app


def help_html() -> str:
    from pathlib import Path
    return (Path(__file__).parent / "ui" / "help.html").read_text(encoding="utf-8")


def get_key() -> str:
    k = cfg.get("telemetry.collector_key", "")
    if not k:
        k = secrets.token_urlsafe(24)
        cfg.set("telemetry.collector_key", k)
    return k


def start_collector() -> str:
    if _srv["thread"] and _srv["thread"].is_alive():
        return "já rodando"
    conf = uvicorn.Config(build_app(get_key()), host="127.0.0.1", port=PORT, log_level="warning")
    server = uvicorn.Server(conf)
    server.install_signal_handlers = lambda: None
    t = threading.Thread(target=server.run, daemon=True, name="flora-collector")
    t.start()
    _srv.update(server=server, thread=t)
    return "ok"


def cloudflared_path() -> str | None:
    p = shutil.which("cloudflared")
    if p:
        return p
    import os
    for c in (r"C:\Program Files (x86)\cloudflared\cloudflared.exe", r"C:\Program Files\cloudflared\cloudflared.exe",
              str(DATA / "bin" / "cloudflared.exe"), str(DATA / "bin" / "cloudflared")):
        if os.path.exists(c):
            return c
    return None


def download_cloudflared() -> str:
    """Baixa o cloudflared direto do GitHub para data/bin (sem winget, sem admin)."""
    import platform
    import requests
    mach = platform.machine().lower()
    if sys.platform == "win32":
        name, out = ("cloudflared-windows-386.exe" if "86" in mach and "64" not in mach else "cloudflared-windows-amd64.exe"), "cloudflared.exe"
    elif sys.platform == "darwin":
        raise RuntimeError("no macOS instale com: brew install cloudflared")
    else:
        name, out = ("cloudflared-linux-arm64" if "arm" in mach or "aarch" in mach else "cloudflared-linux-amd64"), "cloudflared"
    dest = DATA / "bin"
    dest.mkdir(parents=True, exist_ok=True)
    r = requests.get(f"https://github.com/cloudflare/cloudflared/releases/latest/download/{name}", timeout=180, stream=True)
    if r.status_code != 200:
        raise RuntimeError(f"download do cloudflared falhou (HTTP {r.status_code})")
    tmp = dest / (out + ".part")
    with open(tmp, "wb") as f:
        for chunk in r.iter_content(1 << 16):
            f.write(chunk)
    if tmp.stat().st_size < 5_000_000:
        tmp.unlink(missing_ok=True)
        raise RuntimeError("download do cloudflared veio incompleto")
    final = dest / out
    tmp.replace(final)
    final.chmod(0o755)
    return str(final)


def _spawn(cmd: list[str], pattern: str, timeout: float) -> tuple[subprocess.Popen | None, str]:
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace",
                         creationflags=0x08000000 if sys.platform == "win32" else 0)
    found: list[str] = []
    tail: deque = deque(maxlen=8)

    def reader() -> None:
        for line in p.stdout:  # type: ignore[union-attr]
            tail.append(line.strip())
            m = re.search(pattern, line)
            if m and not found:
                found.append(m.group(0))
    threading.Thread(target=reader, daemon=True).start()
    end = time.time() + timeout
    while time.time() < end and not found and p.poll() is None:
        time.sleep(0.3)
    if not found:
        try:
            p.terminate()
        except Exception:  # noqa: BLE001
            pass
        _srv["last_error"] = " | ".join(list(tail)[-3:])[:300]
        return None, ""
    return p, found[0]


def _try_providers(timeout: float) -> tuple[subprocess.Popen, str, str]:
    """Tenta, em ordem: cloudflared (QUIC) -> cloudflared (HTTP/2, passa em redes que bloqueiam UDP) -> localhost.run via ssh."""
    local = f"http://127.0.0.1:{PORT}"
    exe = cloudflared_path()
    if not exe and cfg.get("telemetry.auto_download", True):
        try:
            exe = download_cloudflared()
        except Exception as e:  # noqa: BLE001
            _srv["last_error"] = str(e)
    plans = []
    if exe:
        base = [exe, "tunnel", "--no-autoupdate", "--url", local]
        plans.append(("cloudflared", base, r"https://[\w-]+\.trycloudflare\.com"))
        plans.append(("cloudflared-http2", base + ["--protocol", "http2"], r"https://[\w-]+\.trycloudflare\.com"))
    ssh = shutil.which("ssh")
    if ssh:
        plans.append(("localhost.run", [ssh, "-o", "StrictHostKeyChecking=accept-new", "-o", "ServerAliveInterval=30", "-o", "ExitOnForwardFailure=yes",
                                         "-R", f"80:127.0.0.1:{PORT}", "nokey@localhost.run"], r"https://[\w-]+\.(?:lhr\.life|localhost\.run)"))
    if not plans:
        raise RuntimeError("sem cloudflared e sem ssh. Use o botão para baixar o cloudflared.")
    for name, cmd, pat in plans:
        p, url = _spawn(cmd, pat, timeout)
        if p:
            return p, url, name
    raise RuntimeError("não consegui abrir o túnel (" + (_srv.get("last_error") or "sem resposta") + "). Veja a internet/antivírus.")


def start_tunnel(timeout: float = 35) -> str:
    """Abre o túnel e liga um vigia que o reabre sozinho se cair. Devolve a URL pública."""
    if _srv["tunnel"] and _srv["tunnel"].poll() is None and _srv["url"]:
        return _srv["url"]
    p, url, prov = _try_providers(timeout)
    _srv.update(tunnel=p, url=url, provider=prov, since=time.time(), want=True)
    if not (_srv.get("watch") and _srv["watch"].is_alive()):
        t = threading.Thread(target=_watch, daemon=True, name="flora-tunnel-watch")
        _srv["watch"] = t
        t.start()
    return url


def _healthy(url: str) -> bool:
    import requests
    try:
        r = requests.get(url + "/health", timeout=10)
        return r.status_code == 200
    except requests.RequestException:
        return False


def _watch() -> None:
    """Vigia: a cada 20 s confere o processo e a URL; reabre (com espera crescente) e avisa quando o endereço muda."""
    fails, backoff = 0, 5
    while _srv.get("want"):
        time.sleep(WATCH_S)
        if not _srv.get("want"):
            break
        p = _srv.get("tunnel")
        dead = (p is None) or p.poll() is not None
        if not dead:
            fails = 0 if _healthy(_srv["url"]) else fails + 1
        if not dead and fails < 3:
            backoff = 5
            continue
        old = _srv.get("url", "")
        _srv["restarts"] = _srv.get("restarts", 0) + 1
        try:
            if p and p.poll() is None:
                p.terminate()
            np_, url, prov = _try_providers(35)
            _srv.update(tunnel=np_, url=url, provider=prov, since=time.time())
            fails, backoff = 0, 5
            if url != old:
                _srv["changed"] = time.time()
                try:
                    from .telemetry import on_tunnel_changed
                    on_tunnel_changed(url)
                except Exception:  # noqa: BLE001
                    pass
        except Exception as e:  # noqa: BLE001
            _srv["last_error"] = str(e)[:300]
            time.sleep(backoff)
            backoff = min(backoff * 2, 300)


def stop_tunnel() -> None:
    _srv["want"] = False
    p = _srv.get("tunnel")
    if p and p.poll() is None:
        p.terminate()
    _srv.update(tunnel=None, url="")


def stop_all() -> None:
    stop_tunnel()
    s = _srv.get("server")
    if s:
        s.should_exit = True
    _srv.update(server=None, thread=None)


def status() -> dict:
    return {"collector": bool(_srv["thread"] and _srv["thread"].is_alive()), "tunnel": bool(_srv["tunnel"] and _srv["tunnel"].poll() is None),
            "url": _srv["url"], "cloudflared": bool(cloudflared_path()), "port": PORT, "provider": _srv.get("provider", ""),
            "restarts": _srv.get("restarts", 0), "last_error": _srv.get("last_error", ""),
            "uptime_s": int(time.time() - _srv["since"]) if _srv.get("since") and _srv["tunnel"] else 0,
            "url_changed_at": _srv.get("changed", 0), "ssh": bool(shutil.which("ssh"))}


def machines() -> list[dict]:
    out = []
    for f in sorted(DIR.glob("*.jsonl")) if DIR.exists() else []:
        try:
            lines = f.read_text(encoding="utf-8").splitlines()
            last = json.loads(lines[-1])
        except Exception:
            continue
        logs = []
        for ln in lines[-30:]:
            try:
                logs += json.loads(ln).get("logs", [])
            except Exception:
                pass
        out.append({"machine": f.stem, "name": last.get("name", ""), "version": last.get("version"), "os": last.get("os"), "python": last.get("python"),
                    "features": last.get("features", {}), "last_seen": last.get("received"), "reports": len(lines), "logs": logs[-40:]})
    return out
