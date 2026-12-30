"""Servidor web local (FastAPI): serve a interface (PC e celular), API REST e WebSocket de eventos."""
from __future__ import annotations

import asyncio
import re
import hashlib
import json
import socket
from pathlib import Path

import uvicorn
from fastapi import Depends, FastAPI, HTTPException, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .config import DATA, KEY_NAMES, cfg, keys_status, set_key, get_keys
from .engines import persona
from . import hardening
from .providers import audio_utils, image as imagegen, stt, tts, vision
from .providers.llm import all_providers
from . import auth, release, system, updater
from .tools import google_tools
from .tools.mcp_client import CATALOG, prerequisites
from .tools.registry import Ctx

UI_DIR = Path(__file__).parent / "ui"
LOCAL = {"127.0.0.1", "::1", "localhost"}
PROXY_HEADERS = ("cf-connecting-ip", "cf-ray", "x-forwarded-for", "x-forwarded-host", "forwarded", "x-real-ip", "cf-visitor")
LOCAL_ONLY_SECTIONS = {"mcp_servers", "permissions", "tools", "web", "discord", "routines", "intent", "code", "updates", "ui", "google", "home", "bot", "homekit", "telemetry", "legal", "people", "console", "login", "vtuber", "stage"}


def lan_ip() -> str:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def build_app(flora) -> FastAPI:
    api = FastAPI(title="Flora", docs_url=None, redoc_url=None)

    def is_local(request) -> bool:
        """Local = veio do próprio PC E não passou por proxy/túnel (Cloudflare, ngrok…). Um túnel conecta de 127.0.0.1,
        então sem checar esses cabeçalhos a internet inteira pareceria "local"."""
        return (request.client.host if request.client else "") in LOCAL and not any(h in request.headers for h in PROXY_HEADERS)

    @api.exception_handler(Exception)
    async def _any_error(request: Request, exc: Exception):
        import traceback
        tb = traceback.format_exc()
        try:
            print(f"[erro] {request.method} {request.url.path}\n{tb}", flush=True)
            flora.bus.emit("log", level="error", text=f"{request.method} {request.url.path}: {type(exc).__name__}: {exc}")
        except Exception:  # noqa: BLE001
            pass
        return JSONResponse({"detail": f"Erro interno em {request.url.path}: {type(exc).__name__}: {str(exc)[:200]}. Rode a Varredura no Console para gerar um relatório."}, status_code=500)

    def client_ip(request) -> str:
        return request.headers.get("cf-connecting-ip") or request.headers.get("x-forwarded-for", "").split(",")[0].strip() or (request.client.host if request.client else "?")

    OPEN_PATHS = ("/", "/index.html", "/favicon.ico", "/api/ping", "/api/session", "/ajuda", "/help", "/palco")
    OPEN_PREFIX = ("/static/", "/ajuda/", "/api/session/")

    @api.middleware("http")
    async def login_guard(request: Request, call_next):
        """Com senha configurada, nada da API funciona sem a sessão do dia."""
        p = request.url.path
        if auth.enabled() and p not in OPEN_PATHS and not p.startswith(OPEN_PREFIX) and not auth.valid_cookie(request.cookies.get(auth.COOKIE)):
            return JSONResponse({"detail": "login_required"}, status_code=401)
        if release.state.get("required_pending") and p.startswith("/api/") and not p.startswith(("/api/session", "/api/release", "/api/ping", "/api/updates")):
            return JSONResponse({"detail": "update_required", "version": (release.state.get("latest") or {}).get("version", "")}, status_code=426)
        return await call_next(request)

    @api.middleware("http")
    async def lan_guard(request: Request, call_next):
        """Fora do PC só entra se o acesso pela rede estiver ligado (e, nas rotas /api, com token)."""
        if not is_local(request) and not cfg.get("web.lan_access", True):
            return JSONResponse({"detail": "Acesso pela rede desligado. Ligue em Celular e Rede, no PC."}, status_code=403)
        resp = await call_next(request)
        if request.url.path in ("/", "/index.html") or request.url.path.startswith("/api/"):
            resp.headers["Cache-Control"] = "no-store"
        for k, val in hardening.HEADERS.items():
            resp.headers.setdefault(k, val)
        return resp

    def authed(request: Request) -> None:
        if is_local(request):
            return
        token = cfg.get("web.token")
        got = request.headers.get("authorization", "").removeprefix("Bearer ").strip() or request.query_params.get("token", "")
        if not token or got != token:
            raise HTTPException(401, "token inválido")

    def local_only(request: Request) -> None:
        if not is_local(request):
            raise HTTPException(403, "disponível só no PC onde a Flora roda")

    async def body_json(request: Request) -> dict:
        try:
            b = await request.json()
            return b if isinstance(b, dict) else {}
        except ValueError:
            return {}

    # ------------------------------------------------------------ páginas
    @api.get("/ajuda", response_class=HTMLResponse)
    async def help_page() -> Response:
        return HTMLResponse((UI_DIR / "help.html").read_text(encoding="utf-8"))

    @api.get("/", response_class=HTMLResponse)
    async def index() -> Response:
        return HTMLResponse((UI_DIR / "index.html").read_text(encoding="utf-8"))

    @api.get("/api/ping")
    async def ping():
        from . import __version__
        return {"app": "flora", "version": __version__}

    @api.get("/manifest.webmanifest")
    async def manifest():
        return JSONResponse({"name": "Flora", "short_name": "Flora", "start_url": "/", "display": "standalone",
                             "background_color": "#0b0b0f", "theme_color": "#0b0b0f", "icons": []})

    api.mount("/static", StaticFiles(directory=str(UI_DIR)), name="static")

    @api.get("/images/{name}", dependencies=[Depends(authed)])
    async def images(name: str):
        p = (DATA / "images" / Path(name).name)
        if not p.exists():
            raise HTTPException(404)
        return FileResponse(p)

    @api.get("/api/images", dependencies=[Depends(authed)])
    async def gallery():
        d = DATA / "images"
        files = sorted(d.glob("flora_*"), key=lambda p: p.stat().st_mtime, reverse=True)[:60] if d.exists() else []
        return [{"url": f"/images/{p.name}", "name": p.name} for p in files]

    @api.get("/audio/{aid}", dependencies=[Depends(authed)])
    async def audio(aid: str):
        item = flora.audio_cache.get(aid)
        if not item:
            raise HTTPException(404)
        return Response(item[0], media_type=item[1])

    # ------------------------------------------------------------- estado
    @api.get("/api/state", dependencies=[Depends(authed)])
    async def state():
        return flora.state()

    @api.get("/api/dashboard", dependencies=[Depends(authed)])
    async def dashboard():
        llm_keys = sum(1 for p in flora.llm.overview() if (p["keys"] or 0) > 0 or p["no_key"] and False)
        mcp_ok = sum(1 for v in flora.mcp.status.values() if v.get("state") == "ok")
        g = google_tools.status()
        checklist = [
            {"id": "llm", "label": "Pelo menos uma chave de IA", "ok": llm_keys > 0, "page": "ia", "hint": "Cole uma chave grátis do Groq ou Gemini."},
            {"id": "stt", "label": "Reconhecimento de voz (Groq)", "ok": bool(get_keys(["GROQ_API_KEY"])), "page": "ia", "hint": "A mesma chave do Groq serve."},
            {"id": "tts", "label": "Voz da Flora", "ok": bool(tts.available().get("edge")), "page": "ia", "hint": "Instale o núcleo para ter vozes neurais."},
            {"id": "mic", "label": "Escuta por microfone ligada", "ok": bool(flora.voice and flora.voice.running), "page": "ia", "hint": "Ligue em IA e Voz."},
            {"id": "discord", "label": "Discord conectado", "ok": bool(flora.discord.ready), "page": "discord", "hint": "Cole o token do bot."},
            {"id": "google", "label": "Google conectado", "ok": bool(g["connected"]), "page": "google", "hint": "Envie o credentials.json e conecte."},
            {"id": "mcp", "label": "Algum MCP ativo", "ok": mcp_ok > 0, "page": "mcp", "hint": "Ligue o 'fetch' ou 'time' com um clique."},
            {"id": "lan", "label": "Celular liberado", "ok": bool(cfg.get("web.lan_access")), "page": "rede", "hint": "Abra a página Celular e Rede."},
        ]
        return {"checklist": checklist, "llm_history": list(flora.llm.history)[-40:], "providers": flora.llm.overview(),
                "emotion": flora.emotion.snapshot(), "tts": {"engine": tts.last_engine, "error": tts.last_error},
                "mcp_ok": mcp_ok, "tools": len(flora.tools.tools), "uptime": int(__import__("time").time() - flora.started)}

    # ------------------------------------------------------ celular e rede
    @api.get("/api/connect", dependencies=[Depends(local_only)])
    async def connect():
        scheme = "https" if cfg.get("web.https") else "http"
        port = cfg.get("web.port")
        token = cfg.get("web.token")
        ips = []
        for i in system.lan_ips():
            url = f"{scheme}://{i['ip']}:{port}/?token={token}"
            ips.append({**i, "url": url})
        if ips:
            ips[0]["qr"] = system.qr_svg(ips[0]["url"])
        return {"lan_enabled": cfg.get("web.lan_access"), "port": port, "https": cfg.get("web.https"),
                "ips": ips, "firewall": system.firewall_status(), "token": token}

    @api.post("/api/connect/qr", dependencies=[Depends(local_only)])
    async def connect_qr(request: Request):
        b = await body_json(request)
        return {"qr": system.qr_svg(b.get("url", ""))}

    @api.post("/api/firewall", dependencies=[Depends(local_only)])
    async def firewall(request: Request):
        b = await body_json(request)
        msg = await asyncio.to_thread(system.firewall_open, cfg.get("web.port", 8787), "private,domain,public" if b.get("all") else "private,domain")
        return {"result": msg, "firewall": system.firewall_status()}

    @api.post("/api/token/renew", dependencies=[Depends(local_only)])
    async def renew_token():
        import secrets
        cfg.set("web.token", secrets.token_urlsafe(18))
        return {"ok": True}

    @api.post("/api/restart", dependencies=[Depends(local_only)])
    async def restart():
        updater.restart()
        return {"ok": True}

    @api.get("/api/autostart", dependencies=[Depends(local_only)])
    async def autostart_get():
        return {"on": system.autostart_get()}

    @api.put("/api/autostart", dependencies=[Depends(local_only)])
    async def autostart_put(request: Request):
        b = await body_json(request)
        ok = await asyncio.to_thread(system.autostart_set, bool(b.get("on")))
        return {"on": system.autostart_get(), "ok": ok}

    @api.get("/api/logs", dependencies=[Depends(local_only)])
    async def logs():
        ev = [e for e in flora.bus.history if e.get("type") == "log"][-80:]
        return {"file": system.tail_log(150), "events": ev}

    @api.get("/api/tasks/{name}", dependencies=[Depends(local_only)])
    async def task(name: str):
        return system.task_status(name)

    @api.post("/api/system/chromium", dependencies=[Depends(local_only)])
    async def chromium():
        return system.ensure_chromium()

    # --------------------------------------------------------------- chat
    async def _deliver_audio(request: Request, reply: str) -> str | None:
        """PC: fala no alto-falante (em segundo plano). Celular: devolve o áudio para tocar no aparelho."""
        if is_local(request):
            asyncio.create_task(flora.speak(reply))
            return None
        aid = await flora.synth(reply)
        return f"/audio/{aid}" if aid else None

    @api.post("/api/chat", dependencies=[Depends(authed)])
    async def chat(request: Request):
        body = await request.json()
        text = (body.get("text") or "").strip()
        if not text:
            raise HTTPException(400, "texto vazio")
        reply = await flora.brain.respond(text, Ctx(source="ui", is_owner=True, conv="main"))
        audio = await _deliver_audio(request, reply) if body.get("tts") else None
        return {"reply": reply, "audio": audio, "spoken_locally": bool(body.get("tts")) and is_local(request),
                "expression": flora.emotion.last_expression}

    @api.post("/api/voice", dependencies=[Depends(authed)])
    async def voice(request: Request):
        raw = await request.body()
        try:
            wav = await asyncio.to_thread(audio_utils.to_wav16k, raw)
            text = await asyncio.to_thread(stt.transcribe, wav)
        except Exception as e:  # noqa: BLE001
            raise HTTPException(502, str(e)[:200])
        if not text.strip():
            return {"text": "", "reply": "", "audio": None}
        reply = await flora.brain.respond(text, Ctx(source="ui", is_owner=True, conv="main"))
        audio = await _deliver_audio(request, reply)
        return {"text": text, "reply": reply, "audio": audio}

    @api.post("/api/stop_speaking", dependencies=[Depends(authed)])
    async def stop_speaking():
        flora.stop_speaking()
        return {"ok": True}

    @api.get("/api/history", dependencies=[Depends(authed)])
    async def history():
        return flora.memory.recent("main", 60)

    # ------------------------------------------------------------- config
    @api.get("/api/config", dependencies=[Depends(authed)])
    async def get_config():
        d = json.loads(json.dumps(cfg.data))
        d["web"].pop("token", None)
        return d

    @api.put("/api/config")
    async def put_config(request: Request):
        authed(request)
        patch = await request.json()
        if not is_local(request) and LOCAL_ONLY_SECTIONS & set(patch):
            raise HTTPException(403, "essas seções só podem ser editadas no PC")
        patch.get("web", {}).pop("token", None) if isinstance(patch.get("web"), dict) else None
        cfg.update(patch)
        if "voice" in patch:
            (flora.start_voice if cfg.get("voice.enabled") else flora.stop_voice)()
        if "engines" in patch and "game" in patch["engines"] and not patch["engines"]["game"]:
            flora.game.current = None
        return {"ok": True}

    @api.get("/api/keys", dependencies=[Depends(local_only)])
    async def get_keys_api():
        return keys_status()

    @api.put("/api/keys", dependencies=[Depends(local_only)])
    async def put_keys(request: Request):
        body = await request.json()
        for k, v in body.items():
            if k in KEY_NAMES and isinstance(v, str):
                set_key(k, v)
        flora.llm.reset_cooldowns()
        return keys_status()

    # --------------------------------------------------------- provedores
    @api.get("/api/providers", dependencies=[Depends(authed)])
    async def providers():
        return {"providers": flora.llm.overview(), "llm_chain": cfg.get("llm.chain"), "vision_chain": cfg.get("vision.chain"),
                "custom": cfg.get("llm.custom_providers", []), "stt_keys": len(get_keys(["GROQ_API_KEY"]))}

    @api.post("/api/providers/{pid}/models", dependencies=[Depends(authed)])
    async def provider_models(pid: str):
        if pid not in all_providers():
            raise HTTPException(404)
        try:
            return {"models": await asyncio.to_thread(flora.llm.list_models, pid)}
        except Exception as e:  # noqa: BLE001
            raise HTTPException(502, str(e)[:200])

    @api.post("/api/providers/{pid}/test", dependencies=[Depends(authed)])
    async def provider_test(pid: str):
        if pid not in all_providers():
            raise HTTPException(404)
        return {"result": await asyncio.to_thread(flora.llm.test, pid)}

    @api.post("/api/providers/test_all", dependencies=[Depends(authed)])
    async def provider_test_all():
        ids = [p["id"] for p in flora.llm.overview() if (p["keys"] or 0) > 0 or p["no_key"]]
        res = await asyncio.gather(*[asyncio.to_thread(flora.llm.test, i) for i in ids])
        return {"results": dict(zip(ids, res))}

    @api.put("/api/llm/custom", dependencies=[Depends(local_only)])
    async def custom_providers(request: Request):
        lst = await request.json()
        clean = []
        for i, p in enumerate(lst[:3]):
            if p.get("url") and p.get("model"):
                clean.append({"id": f"custom{i + 1}", "name": p.get("name") or f"Personalizado {i + 1}",
                              "url": p["url"].rstrip("/"), "model": p["model"], "env": [f"CUSTOM_API_KEY_{i + 1}"]})
        cfg.set("llm.custom_providers", clean)
        return {"custom": clean}

    # ------------------------------------------------------------- voz
    @api.get("/api/voices", dependencies=[Depends(authed)])
    async def voices():
        try:
            return await tts.list_voices(cfg.get("language", "pt-BR"))
        except Exception as e:  # noqa: BLE001
            raise HTTPException(502, str(e)[:200])

    @api.post("/api/tts/test", dependencies=[Depends(authed)])
    async def tts_test(request: Request):
        b = await body_json(request)
        text = (b.get("text") or "Oi! Eu sou a Flora. Essa é a minha voz.")[:300]
        try:
            data, mime = await tts.synthesize(text, b.get("expression"), b.get("voice"), b.get("engine") or None)
        except Exception as e:  # noqa: BLE001
            raise HTTPException(502, str(e)[:300])
        if is_local(request) and not b.get("browser"):
            asyncio.create_task(asyncio.to_thread(flora.player.play, data, True))
            return {"played": "pc", "engine": tts.last_engine}
        aid = flora._cache_audio(data, mime)
        return {"played": "browser", "audio": f"/audio/{aid}", "engine": tts.last_engine}

    @api.get("/api/voice/status", dependencies=[Depends(authed)])
    async def voice_status():
        v = flora.voice
        return {"mic_running": bool(v and v.running), "mic_error": v.error if v else "", "tts": tts.available(), "tts_engines": tts.engines_info(),
                "tts_engine": tts.last_engine, "tts_error": tts.last_error, "stt_groq_keys": len(get_keys(["GROQ_API_KEY"])), "stt_engines": __import__("flora.providers.stt", fromlist=["x"]).engines_status(),
                "playing": flora.player.is_playing}

    @api.post("/api/voice/diagnose", dependencies=[Depends(local_only)])
    async def voice_diagnose():
        from . import diagnostics
        return await diagnostics.voice_report(flora)

    @api.post("/api/voice/mic_test", dependencies=[Depends(local_only)])
    async def voice_mic_test():
        from . import diagnostics
        return await asyncio.to_thread(diagnostics.mic_test)

    @api.get("/api/mics", dependencies=[Depends(local_only)])
    async def mics():
        try:
            import sounddevice as sd
            return [{"id": i, "name": d["name"]} for i, d in enumerate(sd.query_devices()) if d["max_input_channels"] > 0]
        except Exception as e:  # noqa: BLE001
            raise HTTPException(502, str(e)[:200])

    # ---------------------------------------------------------- ferramentas
    @api.get("/api/tools", dependencies=[Depends(authed)])
    async def tools():
        return flora.tools.public_list()

    @api.put("/api/tools/permission", dependencies=[Depends(local_only)])
    async def tool_perm(request: Request):
        b = await request.json()
        if b.get("permission") not in ("allow", "ask", "deny"):
            raise HTTPException(400)
        perms = dict(cfg.get("permissions", {}))
        perms[b["name"]] = b["permission"]
        cfg.set("permissions", perms)
        return {"ok": True}

    @api.post("/api/tools/run", dependencies=[Depends(local_only)])
    async def tool_run(request: Request):
        b = await request.json()
        out = await flora.tools.call(b.get("name", ""), b.get("args") or {}, Ctx(source="ui", is_owner=True))
        return {"result": out}

    @api.get("/api/pending", dependencies=[Depends(authed)])
    async def pending():
        return list(flora.tools.pending.values())

    @api.post("/api/pending/{pid}", dependencies=[Depends(authed)])
    async def pending_resolve(pid: str, request: Request):
        b = await request.json()
        out = await flora.tools.resolve(pid, bool(b.get("approve")))
        return {"result": out}

    # --------------------------------------------------------------- mente
    @api.get("/api/mind", dependencies=[Depends(authed)])
    async def mind():
        return {"emotion": flora.emotion.snapshot(), "expression": flora.emotion.last_expression,
                "thoughts": flora.memory.notes("thought", 12), "summaries": flora.memory.notes("summary", 5),
                "facts": flora.memory.facts(), "stats": flora.memory.stats()}

    @api.delete("/api/memory/fact/{key}", dependencies=[Depends(authed)])
    async def del_fact(key: str):
        flora.memory.delete_fact(key)
        return {"ok": True}

    @api.post("/api/memory/wipe", dependencies=[Depends(local_only)])
    async def wipe():
        flora.memory.wipe()
        return {"ok": True}

    @api.get("/api/persona", dependencies=[Depends(authed)])
    async def get_persona():
        return {**persona.load(), "_presets": persona.presets()}

    @api.put("/api/persona", dependencies=[Depends(authed)])
    async def put_persona(request: Request):
        d = await request.json()
        d.pop("_presets", None)
        persona.save(d)
        return {"ok": True}

    @api.post("/api/persona/preset/{key}", dependencies=[Depends(authed)])
    async def persona_preset(key: str):
        try:
            return {**persona.apply_preset(key), "_presets": persona.presets()}
        except KeyError:
            raise HTTPException(404)

    @api.get("/api/persona/custom", dependencies=[Depends(authed)])
    async def persona_custom_list():
        return {"items": persona.custom_list(), "current": persona.load().get("preset", "")}

    @api.post("/api/persona/custom", dependencies=[Depends(authed)])
    async def persona_custom_save(body: dict):
        try:
            return {"id": persona.custom_save(body.get("label", ""))}
        except ValueError as e:
            raise HTTPException(400, str(e))

    @api.post("/api/persona/custom/import", dependencies=[Depends(authed)])
    async def persona_custom_import(body: dict):
        try:
            return {"id": persona.custom_import(body)}
        except ValueError as e:
            raise HTTPException(400, str(e))

    @api.post("/api/persona/custom/{key}/apply", dependencies=[Depends(authed)])
    async def persona_custom_apply(key: str):
        try:
            return persona.custom_apply(key)
        except KeyError:
            raise HTTPException(404)

    @api.get("/api/persona/custom/{key}", dependencies=[Depends(authed)])
    async def persona_custom_get(key: str):
        try:
            return persona.custom_export(key)
        except KeyError:
            raise HTTPException(404)

    @api.delete("/api/persona/custom/{key}", dependencies=[Depends(authed)])
    async def persona_custom_del(key: str):
        try:
            persona.custom_delete(key)
        except KeyError:
            raise HTTPException(404)
        return {"ok": True}

    # ------------------------------------------------------------ discord
    @api.get("/api/discord", dependencies=[Depends(authed)])
    async def discord_status():
        return {**flora.discord.status(), "mentions": list(flora.discord.inbox)[-15:]}

    @api.post("/api/discord/restart", dependencies=[Depends(local_only)])
    async def discord_restart():
        cfg.set("discord.enabled", True)
        await flora.discord.start()
        await asyncio.sleep(2)
        return flora.discord.status()

    @api.post("/api/discord/stop", dependencies=[Depends(local_only)])
    async def discord_stop():
        cfg.set("discord.enabled", False)
        await flora.discord.stop()
        return flora.discord.status()

    @api.post("/api/discord/join", dependencies=[Depends(authed)])
    async def discord_join(request: Request):
        b = await request.json()
        return {"result": await flora.discord.join(b.get("channel", ""))}

    @api.post("/api/discord/leave", dependencies=[Depends(authed)])
    async def discord_leave():
        return {"result": await flora.discord.leave()}

    @api.get("/api/discord/channels", dependencies=[Depends(authed)])
    async def discord_channels():
        return flora.discord.channels()

    @api.post("/api/discord/send", dependencies=[Depends(authed)])
    async def discord_send(request: Request):
        b = await request.json()
        return {"result": await flora.discord.send_text(b.get("channel", ""), b.get("text", ""))}

    # ------------------------------------------------------------- Palco (lives)
    from . import stage as stage_mod
    STAGE_EVENTS = {"stage_comment", "stage_reply", "speech_start", "speech_end", "emotion", "mic_level", "heard", "vtuber", "stage_cfg", "message"}

    def _stage_cfg() -> dict:
        c = dict(cfg.get("stage", {}) or {})
        c.pop("token", None)
        c["flora_name"] = persona.load()["name"]
        c["owner_name"] = cfg.get("owner_name", "Mestre")
        return c

    @api.get("/palco")
    async def palco_page(request: Request):
        if request.query_params.get("t") != stage_mod.token():
            return HTMLResponse("<h3 style='font-family:sans-serif'>Palco: link inválido. Copie o endereço na página Palco do app.</h3>", status_code=403)
        return HTMLResponse((UI_DIR / "stage.html").read_text(encoding="utf-8"))

    @api.websocket("/ws/stage")
    async def ws_stage(sock: WebSocket):
        host = sock.client.host if sock.client else ""
        if sock.query_params.get("t") != stage_mod.token():
            await sock.close(code=4401)
            return
        if (host not in LOCAL or any(h in sock.headers for h in PROXY_HEADERS)) and not cfg.get("web.lan_access", True):
            await sock.close(code=4401)
            return
        await sock.accept()
        loop = asyncio.get_running_loop()
        q: asyncio.Queue = asyncio.Queue()
        unsub = flora.bus.subscribe(lambda ev: loop.call_soon_threadsafe(q.put_nowait, ev) if ev.get("type") in STAGE_EVENTS else None)
        try:
            await sock.send_json({"type": "hello", "cfg": _stage_cfg(), "comments": list(flora.stage.comments)[-12:], "expression": flora.emotion.expression()})

            async def pinger():
                while True:
                    await asyncio.sleep(3)
                    await sock.send_json({"type": "tick", "game": flora.game.current or "", "speaking": bool(flora.player.is_playing), "cfg": _stage_cfg()})
            pt = asyncio.create_task(pinger())
            try:
                while True:
                    ev = await q.get()
                    if ev.get("type") == "message" and ev.get("source") != "live":
                        continue
                    await sock.send_json(ev)
            finally:
                pt.cancel()
        except Exception:  # noqa: BLE001
            pass
        finally:
            unsub()

    @api.get("/api/stage", dependencies=[Depends(local_only)])
    async def stage_info(request: Request):
        d = flora.stage.info()
        port = cfg.get("web.port", 8787)
        d["url"] = f"http://127.0.0.1:{port}/palco?t={d['token']}"
        d["cfg"] = _stage_cfg()
        return d

    @api.post("/api/stage/connect", dependencies=[Depends(local_only)])
    async def stage_connect(body: dict):
        loop = asyncio.get_running_loop()
        if "twitch" in body:
            cfg.set("stage.twitch_channel", str(body["twitch"]).strip()[:60])
            (flora.stage.start_twitch(loop) if body["twitch"] else flora.stage.stop_twitch())
        if "youtube" in body:
            cfg.set("stage.youtube_video", str(body["youtube"]).strip()[:120])
            (flora.stage.start_youtube() if body["youtube"] else flora.stage.stop_youtube())
        await asyncio.sleep(0.6)
        return flora.stage.info()

    @api.post("/api/stage/comment", dependencies=[Depends(local_only)])
    async def stage_comment(body: dict):
        c = flora.stage.add_comment(str(body.get("user", "teste")), str(body.get("text", "")), "manual", sub=bool(body.get("sub")))
        if c and body.get("reply"):
            asyncio.create_task(flora.stage.respond_to(c))
        return {"ok": bool(c)}

    @api.post("/api/stage/token/reset", dependencies=[Depends(local_only)])
    async def stage_token_reset():
        cfg.set("stage.token", "")
        return {"token": stage_mod.token()}

    # ------------------------------------------------------------- Corpo de VTuber (VTube Studio)
    @api.get("/api/vtuber", dependencies=[Depends(local_only)])
    async def vt_info():
        return flora.vtuber.info()

    @api.post("/api/vtuber/power", dependencies=[Depends(local_only)])
    async def vt_power(body: dict):
        on = bool(body.get("on"))
        cfg.set("vtuber.enabled", on)
        if on:
            flora.vtuber.start(asyncio.get_running_loop())
        else:
            flora.vtuber.stop()
        return flora.vtuber.info()

    @api.post("/api/vtuber/config", dependencies=[Depends(local_only)])
    async def vt_config(body: dict):
        for k in ("idle", "blink", "auto_gestures", "topmost"):
            if k in body:
                cfg.set("vtuber." + k, bool(body[k]))
        for k in ("mouth_gain", "lipsync_offset_ms", "win_w", "win_h"):
            if k in body:
                cfg.set("vtuber." + k, float(body[k]))
        for k in ("host",):
            if k in body and re.fullmatch(r"[\w.\-]{1,60}", str(body[k])):
                cfg.set("vtuber." + k, str(body[k]))
        if "port" in body:
            cfg.set("vtuber.port", int(body["port"]))
        return flora.vtuber.info()

    @api.post("/api/vtuber/refresh", dependencies=[Depends(local_only)])
    async def vt_refresh():
        if not flora.vtuber.authed:
            raise HTTPException(409, "VTube Studio não conectado")
        await flora.vtuber.refresh()
        return flora.vtuber.info()

    @api.post("/api/vtuber/map", dependencies=[Depends(local_only)])
    async def vt_map(body: dict):
        m = flora.vtuber.mapping()
        slot, ref = str(body.get("slot", "")), str(body.get("hotkey", ""))
        if slot:
            if ref:
                m[slot] = ref
            else:
                m.pop(slot, None)
            cfg.set("vtuber.map", m)
        return flora.vtuber.info()

    @api.post("/api/vtuber/test", dependencies=[Depends(local_only)])
    async def vt_test(body: dict):
        vt = flora.vtuber
        try:
            if body.get("expression"):
                return {"ok": True, "msg": "Expressão: " + await vt.set_expression(body["expression"], force=True)}
            if body.get("animate"):
                return {"ok": True, "msg": "Animação: " + await vt.animate(body["animate"])}
            if body.get("hotkey"):
                return {"ok": True, "msg": "Hotkey: " + await vt.trigger(body["hotkey"])}
            if body.get("speak"):
                await flora.speak(str(body["speak"])[:300])
                return {"ok": True, "msg": "Falando..."}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "msg": str(e)[:200]}
        return {"ok": False, "msg": "nada para testar"}

    @api.put("/api/vtuber/anim", dependencies=[Depends(local_only)])
    async def vt_anim_save(body: dict):
        try:
            flora.vtuber.save_anim(str(body.get("name", "")), body)
        except (ValueError, TypeError, KeyError, IndexError) as e:
            raise HTTPException(400, f"animação inválida: {e}")
        return flora.vtuber.info()

    @api.delete("/api/vtuber/anim/{name}", dependencies=[Depends(local_only)])
    async def vt_anim_del(name: str):
        flora.vtuber.delete_anim(name)
        return flora.vtuber.info()

    @api.get("/api/vtuber/anim/{name}", dependencies=[Depends(local_only)])
    async def vt_anim_get(name: str):
        return flora.vtuber.user_anims().get(name) or {}

    @api.post("/api/vtuber/model", dependencies=[Depends(local_only)])
    async def vt_model(body: dict):
        try:
            await flora.vtuber.load_model(str(body.get("id", "")))
        except Exception as e:  # noqa: BLE001
            raise HTTPException(502, str(e)[:200])
        return flora.vtuber.info()

    @api.post("/api/vtuber/place", dependencies=[Depends(local_only)])
    async def vt_place(body: dict):
        w, h = int(body.get("w") or cfg.get("vtuber.win_w", 420)), int(body.get("h") or cfg.get("vtuber.win_h", 640))
        try:
            msg = await asyncio.to_thread(flora.vtuber.place, str(body.get("corner", "direita baixo")), w, h, 12, bool(cfg.get("vtuber.topmost", True)))
        except Exception as e:  # noqa: BLE001
            raise HTTPException(400, str(e)[:200])
        cfg.set("vtuber.corner", str(body.get("corner", "direita baixo")))
        return {"msg": msg}

    @api.post("/api/vtuber/move", dependencies=[Depends(local_only)])
    async def vt_move(body: dict):
        try:
            await flora.vtuber.move_model(float(body.get("x", 0)), float(body.get("y", 0)), body.get("size"))
        except Exception as e:  # noqa: BLE001
            raise HTTPException(502, str(e)[:200])
        return {"ok": True}

    @api.post("/api/vtuber/launch", dependencies=[Depends(local_only)])
    async def vt_launch():
        return {"msg": flora.vtuber.launch()}

    # ------------------------------------------------------------- HomeKit (ponte para o iPhone)
    @api.get("/api/homekit", dependencies=[Depends(local_only)])
    async def hk_info():
        return flora.homekit.info()

    @api.post("/api/homekit/{action}", dependencies=[Depends(local_only)])
    async def hk_action(action: str):
        if action == "start":
            cfg.set("homekit.enabled", True)
            msg = await asyncio.to_thread(flora.homekit.start)
        elif action == "stop":
            cfg.set("homekit.enabled", False)
            await asyncio.to_thread(flora.homekit.stop)
            msg = "desligada"
        elif action == "firewall":
            from .homekit_bridge import open_firewall
            return {"result": await asyncio.to_thread(open_firewall), **flora.homekit.info()}
        elif action == "reset":
            await asyncio.to_thread(flora.homekit.stop)
            (DATA / "homekit.state").unlink(missing_ok=True)
            msg = "pareamento apagado; ligue de novo para gerar outro código"
        else:
            raise HTTPException(404)
        return {"result": msg, **flora.homekit.info()}

    # ------------------------------------------------------------- testes remotos (diagnóstico opt-in)
    @api.get("/api/telemetry", dependencies=[Depends(local_only)])
    async def tel_status():
        from . import telemetry, collector
        cst = collector.status()
        invite = ""
        if cst["url"]:
            from . import release
            invite = telemetry.make_invite(cst["url"], collector.get_key(), release.ensure_keys() if is_dev() else "")
        return {"invite": invite, "client": telemetry.status(), "collector": cst, "machines": collector.machines(),
                "endpoint": cfg.get("telemetry.endpoint", ""), "machine_name": cfg.get("telemetry.machine_name", "")}

    @api.get("/api/telemetry/preview", dependencies=[Depends(local_only)])
    async def tel_preview():
        from . import telemetry
        return {"preview": telemetry.preview()}

    @api.post("/api/telemetry/join", dependencies=[Depends(local_only)])
    async def tel_join(request: Request):
        """Amigo: cola o convite e dá o consentimento (o front só chama depois de mostrar o preview)."""
        from . import telemetry
        b = await request.json()
        if not b.get("consent"):
            raise HTTPException(400, "consentimento necessário")
        try:
            url, key, pub = telemetry.parse_invite(b.get("code", ""))
        except Exception as e:
            raise HTTPException(400, f"convite inválido: {e}")
        cfg.set("telemetry.endpoint", url)
        cfg.set("telemetry.key", key)
        cfg.set("telemetry.pubkey", pub)
        cfg.set("telemetry.updates", bool(pub))
        cfg.set("telemetry.machine_name", str(b.get("name", ""))[:40])
        cfg.set("telemetry.consent_version", telemetry.CONSENT_VERSION)
        cfg.set("telemetry.enabled", True)
        telemetry.start(flora)
        res = await asyncio.to_thread(telemetry.flush)
        return {"result": res, **telemetry.status()}

    @api.get("/api/telemetry/invite-file", dependencies=[Depends(local_only)])
    async def tel_invite_file():
        from . import telemetry
        if not telemetry.INVITE_FILE.exists():
            raise HTTPException(404, "ligue a rede Flora primeiro")
        return Response(telemetry.INVITE_FILE.read_text(encoding="utf-8"), media_type="text/plain",
                        headers={"Content-Disposition": 'attachment; filename="default_invite.txt"'})

    @api.post("/api/telemetry/leave", dependencies=[Depends(local_only)])
    async def tel_leave():
        from . import telemetry
        cfg.set("telemetry.declined", True)
        cfg.set("telemetry.enabled", False)
        cfg.set("telemetry.endpoint", "")
        cfg.set("telemetry.key", "")
        cfg.set("telemetry.pubkey", "")
        telemetry.stop()
        return telemetry.status()

    @api.post("/api/telemetry/host/{action}", dependencies=[Depends(local_only)])
    async def tel_host(action: str):
        """Você: liga o coletor (127.0.0.1:8788) e o túnel; devolve o código de convite."""
        from . import telemetry, collector
        try:
            if action == "start":
                collector.start_collector()
                url = await asyncio.to_thread(collector.start_tunnel)
                pub = release.ensure_keys() if is_dev() else ""
                cfg.set("telemetry.host_auto", True)
                cfg.set("telemetry.host_signed", bool(pub))
                telemetry.write_invite_file(url)
                return {"invite": telemetry.make_invite(url, collector.get_key(), pub), "url": url, "signed_updates": bool(pub), **collector.status()}
            if action == "stop":
                cfg.set("telemetry.host_auto", False)
                collector.stop_all()
                return collector.status()
            if action == "download":
                path = await asyncio.to_thread(collector.download_cloudflared)
                return {"result": "cloudflared baixado em " + path, **collector.status()}
            if action == "install":
                def _inst():
                    r = system._ps("winget install --id Cloudflare.cloudflared -e --accept-source-agreements --accept-package-agreements", timeout=300)
                    return (r.stdout or "") + (r.stderr or "")
                r = await asyncio.to_thread(_inst)
                return {"result": str(r)[-500:], **collector.status()}
        except Exception as e:
            raise HTTPException(400, str(e))
        raise HTTPException(404)

    # ------------------------------------------------------------- legal (termos / privacidade)
    LEGAL_VERSION = "1.0"
    LEGAL_FILES = {"termos": "TERMOS_DE_USO.md", "privacidade": "POLITICA_DE_PRIVACIDADE.md", "registros": "REGISTROS_E_FORMALIZACAO.md"}

    @api.get("/api/legal", dependencies=[Depends(authed)])
    async def legal_get():
        base = Path(__file__).resolve().parents[1]
        docs = {}
        for k, fn in LEGAL_FILES.items():
            f = base / "docs" / "legal" / fn
            docs[k] = f.read_text(encoding="utf-8") if f.exists() else "(documento não encontrado)"
        return {"version": LEGAL_VERSION, "accepted": cfg.get("legal.accepted_version") == LEGAL_VERSION,
                "company": "Loborgy Studios", "docs": docs}

    @api.post("/api/legal/accept", dependencies=[Depends(local_only)])
    async def legal_accept():
        import time as _t
        cfg.set("legal.accepted_version", LEGAL_VERSION)
        cfg.set("legal.accepted_at", _t.time())
        return {"ok": True}

    # ------------------------------------------------------------- console / varredura
    @api.post("/api/console", dependencies=[Depends(local_only)])
    async def console_run(request: Request):
        from . import console
        b = await request.json()
        return await console.run(flora, str(b.get("cmd", ""))[:2000])

    @api.get("/api/console/reports", dependencies=[Depends(local_only)])
    async def console_reports():
        from . import console
        return {"files": [p.name for p in sorted(console.REPORTS.glob("flora-report-*.txt"), reverse=True)], "shell": bool(cfg.get("console.shell"))}

    @api.get("/api/console/report/{name}", dependencies=[Depends(local_only)])
    async def console_report(name: str):
        from . import console
        p = console.REPORTS / Path(name).name
        if not p.exists():
            raise HTTPException(404)
        return Response(p.read_text(encoding="utf-8"), media_type="text/plain; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="{p.name}"'})

    # ------------------------------------------------------------- sessão / login diário
    DEV_HASH = "e10a649cea95ffa2980b921126d3c7275d4e4117c265fae5513732c13e33cf8a"     # hash do e-mail do desenvolvedor: só liberta o MENU de dev; a segurança real é a chave de assinatura

    def is_dev() -> bool:
        return hashlib.sha256((cfg.get("account.email", "") or "").strip().lower().encode()).hexdigest() == DEV_HASH

    def _session_info(request: Request) -> dict:
        on = auth.enabled()
        return {"login": on, "authed": (not on) or auth.valid_cookie(request.cookies.get(auth.COOKIE)), "local": is_local(request),
                "prompted": bool(cfg.get("login.prompted")), "reset_hour": int(cfg.get("login.reset_hour", 4)),
                "email": cfg.get("account.email", ""), "dev": is_dev(), "locked": auth.throttle(client_ip(request))}

    def _set_cookie(resp: Response, request: Request) -> None:
        val, age = auth.make_cookie()
        resp.set_cookie(auth.COOKIE, val, max_age=age, httponly=True, samesite="lax", secure=request.url.scheme == "https", path="/")

    @api.get("/api/session")
    async def session_get(request: Request):
        return _session_info(request)

    @api.post("/api/session/login")
    async def session_login(request: Request):
        ip = client_ip(request)
        wait = auth.throttle(ip)
        if wait:
            raise HTTPException(429, f"Muitas tentativas. Tente de novo em {wait}s.")
        b = await body_json(request)
        if not auth.enabled() or not await asyncio.to_thread(auth.verify, str(b.get("password", ""))):
            auth.fail(ip)
            raise HTTPException(401, "Senha incorreta.")
        auth.ok(ip)
        resp = JSONResponse(_session_info(request) | {"authed": True})
        _set_cookie(resp, request)
        return resp

    @api.post("/api/session/logout")
    async def session_logout():
        resp = JSONResponse({"ok": True})
        resp.delete_cookie(auth.COOKIE, path="/")
        return resp

    @api.post("/api/session/setup")
    async def session_setup(request: Request):
        """Primeira senha: só no PC e só se ainda não existir uma."""
        if not is_local(request) or auth.enabled():
            raise HTTPException(403, "indisponível")
        b = await body_json(request)
        try:
            await asyncio.to_thread(auth.set_password, str(b.get("password", "")))
        except ValueError as e:
            raise HTTPException(400, str(e))
        if b.get("email"):
            cfg.set("account.email", str(b["email"]).strip()[:120])
        cfg.set("login.prompted", True)
        resp = JSONResponse(_session_info(request) | {"authed": True, "login": True})
        _set_cookie(resp, request)
        return resp

    @api.post("/api/session/skip")
    async def session_skip(request: Request):
        if is_local(request) and not auth.enabled():
            cfg.set("login.prompted", True)
        return {"ok": True}

    @api.post("/api/session/password")
    async def session_password(request: Request):
        if not auth.valid_cookie(request.cookies.get(auth.COOKIE)) or not is_local(request):
            raise HTTPException(401, "login_required")
        b = await body_json(request)
        if auth.enabled() and not await asyncio.to_thread(auth.verify, str(b.get("old", ""))):
            raise HTTPException(401, "Senha atual incorreta.")
        if b.get("remove"):
            auth.remove_password()
            return {"ok": True, "login": False}
        try:
            await asyncio.to_thread(auth.set_password, str(b.get("new", "")))
        except ValueError as e:
            raise HTTPException(400, str(e))
        resp = JSONResponse({"ok": True, "login": True})
        _set_cookie(resp, request)
        return resp

    @api.post("/api/account")
    async def account_set(request: Request):
        if not auth.valid_cookie(request.cookies.get(auth.COOKIE)) or not is_local(request):
            raise HTTPException(401, "login_required")
        b = await body_json(request)
        if "email" in b:
            cfg.set("account.email", str(b["email"]).strip()[:120])
        if "reset_hour" in b:
            cfg.set("login.reset_hour", max(0, min(23, int(b["reset_hour"]))))
        return _session_info(request)

    # ------------------------------------------------------------- canal de atualização assinado

    def _need_dev() -> None:
        if not is_dev():
            raise HTTPException(403, "Opções de desenvolvedor: entre com o e-mail do desenvolvedor em Segurança.")

    @api.get("/api/release")
    async def release_info():
        info = {"paired": release.paired(), "state": {k: v for k, v in release.state.items() if k != "applied"}, "dev": is_dev(),
                "current": __import__("flora").__version__}
        if is_dev():
            info |= {"has_key": bool(release.public_key()), "pubkey": release.public_key(), "releases": release.list_releases()}
        return info

    @api.post("/api/release/check")
    async def release_check():
        await asyncio.to_thread(release.check)
        return {k: v for k, v in release.state.items() if k != "applied"}

    @api.post("/api/release/apply")
    async def release_apply():
        st = await asyncio.to_thread(release.apply_latest)
        return {k: v for k, v in st.items() if k != "applied"}

    @api.post("/api/release/dev/keygen", dependencies=[Depends(local_only)])
    async def release_keygen():
        _need_dev()
        return {"pubkey": await asyncio.to_thread(release.ensure_keys)}

    @api.post("/api/release/dev/publish", dependencies=[Depends(local_only)])
    async def release_publish(request: Request):
        _need_dev()
        b = await body_json(request)
        notes = [n.strip() for n in str(b.get("notes", "")).splitlines() if n.strip()]
        pip = [p.strip() for p in str(b.get("pip", "")).replace(",", "\n").splitlines() if p.strip()]
        try:
            rel = await asyncio.to_thread(release.build_and_publish, str(b.get("version", "")).strip(), str(b.get("name", "")), notes,
                                          bool(b.get("required")), str(b.get("min_version", "")), pip)
        except (ValueError, RuntimeError) as e:
            raise HTTPException(400, str(e))
        return rel

    @api.delete("/api/release/dev/{version}", dependencies=[Depends(local_only)])
    async def release_unpublish(version: str):
        _need_dev()
        release.unpublish(version)
        return {"ok": True}

    # ------------------------------------------------------------- pessoas (registro privado)
    @api.get("/api/people", dependencies=[Depends(local_only)])
    async def people_get():
        from .engines import people
        rows = people.list_people()
        for r in rows:
            r["days_to_birthday"] = people.days_until_birthday(r)
        return {"people": rows, "relations": people.RELATIONS}

    @api.post("/api/people", dependencies=[Depends(local_only)])
    async def people_save(request: Request):
        from .engines import people
        try:
            return people.upsert(await request.json())
        except ValueError as e:
            raise HTTPException(400, str(e))

    @api.delete("/api/people/{pid}", dependencies=[Depends(local_only)])
    async def people_del(pid: str):
        from .engines import people
        people.delete(pid)
        return {"ok": True}

    # ------------------------------------------------------------- bot do Discord (comandos)
    @api.get("/api/bot", dependencies=[Depends(authed)])
    async def bot_info():
        from . import botengine
        c = flora.discord.client
        out = {"cfg": cfg.get("bot", {}), "running": bool(c and flora.discord.ready), "errors": getattr(flora.discord, "bot_errors", [])}
        if c and hasattr(c, "tree"):
            out.update(botengine.stats(c))
            cats = {}
            for cmd in c.walk_commands():
                if cmd.hidden:
                    continue
                cats.setdefault(getattr(cmd.cog, "cat", "geral"), []).append(cmd.qualified_name)
            out["by_cat"] = {k: sorted(v) for k, v in cats.items()}
        return out

    # ------------------------------------------------------------- casa inteligente
    @api.get("/api/home", dependencies=[Depends(local_only)])
    async def home_get():
        from .tools import smarthome
        h = dict(cfg.get("home", {}))
        keys = {k: bool(get_keys([k])) for k in ("HASS_TOKEN", "HUE_APP_KEY", "MQTT_PASSWORD")}
        return {"cfg": h, "keys": keys, "ha": await asyncio.to_thread(smarthome.ha_test) if keys["HASS_TOKEN"] else {"ok": False, "error": "sem token"}}

    @api.get("/api/home/devices", dependencies=[Depends(local_only)])
    async def home_devices():
        from .tools import smarthome
        try:
            st = await asyncio.to_thread(smarthome._ha, "GET", "/api/states")
        except Exception as e:  # noqa: BLE001
            raise HTTPException(502, str(e)[:200])
        keep = ("light", "switch", "scene", "script", "media_player", "climate", "cover", "fan", "lock", "sensor", "binary_sensor")
        return [{"id": x["entity_id"], "name": x.get("attributes", {}).get("friendly_name", x["entity_id"]), "state": x["state"],
                 "domain": x["entity_id"].split(".")[0], "unit": x.get("attributes", {}).get("unit_of_measurement", "")}
                for x in st if x["entity_id"].split(".")[0] in keep][:400]

    @api.post("/api/home/control", dependencies=[Depends(local_only)])
    async def home_control(request: Request):
        from .tools import smarthome
        b = await request.json()
        fn = smarthome.home_secure if b.get("secure") else smarthome.home_control
        args = (b.get("device", ""), b.get("action", "")) + (() if b.get("secure") else (str(b.get("value", "")),))
        return {"result": await asyncio.to_thread(fn, *args)}

    @api.post("/api/home/hue_pair", dependencies=[Depends(local_only)])
    async def home_hue_pair(request: Request):
        from .tools import smarthome
        b = await request.json()
        try:
            return {"result": await asyncio.to_thread(smarthome.hue_pair, b.get("bridge", "").strip())}
        except Exception as e:  # noqa: BLE001
            raise HTTPException(502, f"Não consegui falar com a bridge: {e}")

    # ------------------------------------------------------------- google
    @api.get("/api/google", dependencies=[Depends(authed)])
    async def google_status():
        return google_tools.status()

    @api.post("/api/google/credentials", dependencies=[Depends(local_only)])
    async def google_cred(request: Request):
        raw = await request.body()
        try:
            return {"ok": True, **google_tools.save_credentials(raw)}
        except google_tools.GoogleError as e:
            raise HTTPException(400, str(e))

    @api.post("/api/google/login", dependencies=[Depends(local_only)])
    async def google_login():
        try:
            msg = await asyncio.to_thread(google_tools.login)
            return {"result": msg}
        except Exception as e:  # noqa: BLE001
            raise HTTPException(400, google_tools.explain(e))

    @api.post("/api/google/logout", dependencies=[Depends(local_only)])
    async def google_logout():
        return {"result": google_tools.logout()}

    @api.post("/api/google/test", dependencies=[Depends(local_only)])
    async def google_test():
        return await asyncio.to_thread(google_tools.test)

    # ---------------------------------------------------------------- MCP
    def mcp_payload() -> dict:
        servers = cfg.get("mcp_servers") or {}
        status = {k: dict(v) for k, v in flora.mcp.status.items()}
        for name in servers:
            status.setdefault(name, {"state": "off" if not servers[name].get("enabled", True) else "starting", "error": "", "tools": []})
        return {"servers": servers, "status": status, "catalog": CATALOG, "prereq": prerequisites(),
                "node_task": system.task_status("node")}

    @api.get("/api/mcp", dependencies=[Depends(authed)])
    async def mcp_info():
        return mcp_payload()

    @api.get("/api/mcp/{name}/tools", dependencies=[Depends(authed)])
    async def mcp_tools(name: str):
        return flora.mcp.tools_of(name)

    @api.put("/api/mcp", dependencies=[Depends(local_only)])
    async def mcp_set(request: Request):
        cfg.set("mcp_servers", await request.json())
        await flora.mcp.reload()
        return mcp_payload()

    @api.post("/api/mcp/{name}", dependencies=[Depends(local_only)])
    async def mcp_upsert(name: str, request: Request):
        """Cria/edita um servidor e (re)inicia. Corpo: {command,args,env,enabled,trust}."""
        spec = await request.json()
        name = "".join(c for c in name if c.isalnum() or c in "-_")[:32]
        if not name or not spec.get("command"):
            raise HTTPException(400, "nome e comando são obrigatórios")
        servers = dict(cfg.get("mcp_servers") or {})
        servers[name] = {"command": spec["command"], "args": [str(a) for a in spec.get("args", [])],
                         "env": {str(k): str(v) for k, v in (spec.get("env") or {}).items()},
                         "enabled": bool(spec.get("enabled", True)), "trust": spec.get("trust", "ask")}
        cfg.set("mcp_servers", servers)
        if servers[name]["enabled"]:
            await flora.mcp.start_one(name, servers[name], wait=False)
        else:
            await flora.mcp.stop_one(name)
            flora.mcp.status[name] = {"state": "off", "error": "", "tools": []}
        return mcp_payload()

    @api.delete("/api/mcp/{name}", dependencies=[Depends(local_only)])
    async def mcp_delete(name: str):
        servers = dict(cfg.get("mcp_servers") or {})
        servers.pop(name, None)
        cfg.set("mcp_servers", servers)
        await flora.mcp.stop_one(name)
        flora.mcp.status.pop(name, None)
        return mcp_payload()

    @api.post("/api/mcp/{name}/restart", dependencies=[Depends(local_only)])
    async def mcp_restart(name: str):
        await flora.mcp.start_one(name, wait=False)
        return mcp_payload()

    @api.post("/api/mcp_install_node", dependencies=[Depends(local_only)])
    async def mcp_node():
        return system.install_node()

    # -------------------------------------------------------- atualizações
    @api.get("/api/updates", dependencies=[Depends(local_only)])
    async def updates_info():
        from . import __version__
        return {"version": __version__, "history": updater.history(), "backups": updater.backups(),
                "inbox": updater.inbox(), "pip": updater.pip_status()}

    @api.post("/api/updates/inspect", dependencies=[Depends(local_only)])
    async def updates_inspect(request: Request):
        raw = await request.body()
        try:
            return updater.inspect(raw)
        except updater.UpdateError as e:
            raise HTTPException(400, str(e))

    @api.post("/api/updates/apply", dependencies=[Depends(local_only)])
    async def updates_apply(request: Request):
        if release.paired() and not is_dev():
            raise HTTPException(403, "As atualizações chegam sozinhas, assinadas pelo desenvolvedor. Instalar zip na mão está desativado por segurança.")
        raw = await request.body()
        try:
            res = await asyncio.to_thread(updater.apply, raw, "upload")
        except updater.UpdateError as e:
            raise HTTPException(400, str(e))
        return res

    @api.post("/api/updates/apply_inbox", dependencies=[Depends(local_only)])
    async def updates_apply_inbox(request: Request):
        b = await request.json()
        p = updater.INBOX / Path(b.get("file", "")).name
        if not p.exists():
            raise HTTPException(404, "pacote não encontrado em data/updates")
        try:
            return await asyncio.to_thread(updater.apply, p.read_bytes(), "pasta")
        except updater.UpdateError as e:
            raise HTTPException(400, str(e))

    @api.post("/api/updates/rollback", dependencies=[Depends(local_only)])
    async def updates_rollback(request: Request):
        b = await request.json()
        try:
            return await asyncio.to_thread(updater.rollback, b.get("id", ""))
        except updater.UpdateError as e:
            raise HTTPException(400, str(e))

    @api.get("/api/updates/pip", dependencies=[Depends(local_only)])
    async def updates_pip():
        return updater.pip_status()

    # -------------------------------------------------------- visão/imagem
    @api.post("/api/see", dependencies=[Depends(authed)])
    async def see(request: Request):
        b = await request.json()
        q = b.get("question") or "Descreva o que você vê."
        grab = vision.capture_camera if b.get("kind") == "camera" else vision.capture_screen
        img = await asyncio.to_thread(grab)
        text = await asyncio.to_thread(vision.describe, flora.llm, img, q)
        flora.brain.screen_context = text
        return {"text": text}

    @api.get("/api/image/engines", dependencies=[Depends(authed)])
    async def image_engines():
        return {"engines": imagegen.engines_status(), "current": cfg.get("image.engine", "auto"), "nsfw": bool(cfg.get("image.nsfw")),
                "fallback": bool(cfg.get("image.fallback", True))}

    @api.post("/api/image/test/{engine}", dependencies=[Depends(authed)])
    async def image_test(engine: str):
        r = await asyncio.to_thread(imagegen.test_engine, engine)
        if r.get("file"):
            r["url"] = "/images/" + r.pop("file")
        return r

    @api.get("/api/image/horde-models", dependencies=[Depends(authed)])
    async def horde_models():
        try:
            m = await asyncio.to_thread(imagegen.horde_models, True)
        except Exception as e:  # noqa: BLE001
            raise HTTPException(502, str(e)[:200])
        return {"models": sorted(m.items(), key=lambda kv: -kv[1])[:60]}

    @api.post("/api/image", dependencies=[Depends(authed)])
    async def image(request: Request):
        b = await request.json()
        n = max(1, min(int(b.get("count", 1) or 1), 12))
        try:
            files = await asyncio.to_thread(imagegen.generate_many, b.get("prompt", ""), n, b.get("engine") or None, b.get("nsfw"))
        except Exception as e:  # noqa: BLE001
            raise HTTPException(502, str(e)[:300])
        return {"urls": [f"/images/{f}" for f in files]}

    @api.get("/api/game", dependencies=[Depends(authed)])
    async def game():
        return flora.game.status()


    @api.get("/api/security/files", dependencies=[Depends(authed)])
    async def security_files():
        return hardening.status()

    @api.post("/api/security/files/recheck", dependencies=[Depends(authed)])
    async def security_recheck():
        hardening.lock_down()
        return await asyncio.to_thread(hardening.verify)

    @api.get("/api/game/diary", dependencies=[Depends(authed)])
    async def game_diary():
        return {"diary": flora.game.diary(), "status": flora.game.status()}

    # ---------------------------------------------------------- websocket
    @api.websocket("/ws")
    async def ws(sock: WebSocket):
        host = sock.client.host if sock.client else ""
        if auth.enabled() and not auth.valid_cookie(sock.cookies.get(auth.COOKIE)):
            await sock.close(code=4401)
            return
        if (host not in LOCAL or any(h in sock.headers for h in PROXY_HEADERS)) and (not cfg.get("web.lan_access", True) or sock.query_params.get("token") != cfg.get("web.token")):
            await sock.close(code=4401)
            return
        await sock.accept()
        loop = asyncio.get_running_loop()
        q: asyncio.Queue = asyncio.Queue()
        unsub = flora.bus.subscribe(lambda ev: loop.call_soon_threadsafe(q.put_nowait, ev))
        try:
            await sock.send_json({"type": "hello", "state": flora.state()})

            async def reader():
                while True:
                    msg = await sock.receive_json()
                    if msg.get("type") == "ping":
                        await sock.send_json({"type": "pong"})
            rt = asyncio.create_task(reader())
            while True:
                get = asyncio.create_task(q.get())
                done, _ = await asyncio.wait({get, rt}, return_when=asyncio.FIRST_COMPLETED)
                if rt in done:
                    get.cancel()
                    try:
                        rt.result()
                    except Exception:  # noqa: BLE001  (aba fechada: desconexão normal)
                        pass
                    break
                await sock.send_json(get.result())
        except (WebSocketDisconnect, RuntimeError):
            pass
        finally:
            unsub()

    return api


def _ensure_cert() -> tuple[str, str]:
    """Certificado autoassinado para HTTPS na rede local (necessário para o microfone no celular)."""
    import datetime as dt
    import ipaddress
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID
    crt, key = DATA / "cert.pem", DATA / "key.pem"
    if crt.exists() and key.exists():
        return str(crt), str(key)
    k = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Flora")])
    now = dt.datetime.now(dt.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(k.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(now)
            .not_valid_after(now + dt.timedelta(days=825))
            .add_extension(x509.SubjectAlternativeName([x509.DNSName("localhost"),
                                                        x509.IPAddress(ipaddress.ip_address("127.0.0.1")),
                                                        x509.IPAddress(ipaddress.ip_address(lan_ip()))]), critical=False)
            .sign(k, hashes.SHA256()))
    crt.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    key.write_bytes(k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.TraditionalOpenSSL,
                                    serialization.NoEncryption()))
    return str(crt), str(key)


async def serve(flora) -> None:
    host = "0.0.0.0" if cfg.get("web.lan_access", True) else "127.0.0.1"
    kwargs = {}
    if cfg.get("web.https"):
        kwargs["ssl_certfile"], kwargs["ssl_keyfile"] = _ensure_cert()
    config = uvicorn.Config(build_app(flora), host=host, port=cfg.get("web.port", 8787), log_level="warning", **kwargs)
    server = uvicorn.Server(config)
    server.install_signal_handlers = lambda: None  # type: ignore[method-assign]
    await server.serve()
