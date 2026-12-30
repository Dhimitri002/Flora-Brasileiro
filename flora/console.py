"""Console da Flora: comandos internos + shell opcional + Varredura que gera um relatório (com segredos removidos)."""
from __future__ import annotations

import json
import os
import platform
import re
import shutil
import socket
import subprocess
import sys
import time
from importlib.metadata import PackageNotFoundError, version

from .config import DATA, ROOT, cfg, get_keys
from .telemetry import redact

REPORTS = DATA / "reports"
REPORTS.mkdir(exist_ok=True)
LOG = DATA / "console.log"
HELP = """Comandos da Flora:
  ajuda                 esta lista
  varredura [--llm]     procura problemas (pacotes, chaves, voz, MCP, portas, rede, logs) e gera um relatório
  relatorio             mostra o último relatório (use o botão 'Baixar' para enviar)
  status                versão, provedores, voz, MCP
  logs [n]              últimas n linhas de log (padrão 60)
  pacotes               versões dos pacotes importantes
  mcp                   estado dos servidores MCP
  rede                  testa conexão com os serviços que a Flora usa
  chaves                quais chaves existem (sem mostrar valores)
  limpar                limpa a tela
  !<comando>            roda no shell do PC (precisa estar ligado em Console → 'Permitir shell')
"""
PKGS = ["fastapi", "uvicorn", "requests", "httpx", "edge-tts", "gTTS", "miniaudio", "sounddevice", "pyttsx3", "imageio-ffmpeg", "numpy", "mcp", "discord.py",
        "PyNaCl", "cryptography", "HAP-python", "segno", "ddgs", "playwright", "psutil", "Pillow", "pywebview", "pystray", "yt-dlp"]
HOSTS = [("api.groq.com", 443, "Groq (IA/STT)"), ("speech.platform.bing.com", 443, "Edge TTS (voz)"), ("translate.google.com", 443, "gTTS (voz)"),
         ("generativelanguage.googleapis.com", 443, "Gemini"), ("duckduckgo.com", 443, "DuckDuckGo"), ("discord.com", 443, "Discord"),
         ("pypi.org", 443, "PyPI"), ("trycloudflare.com", 443, "Cloudflare (túnel)")]


def _ver(p: str) -> str:
    try:
        return version(p)
    except PackageNotFoundError:
        return ""


def _port(p: int) -> bool:
    s = socket.socket()
    s.settimeout(0.4)
    try:
        return s.connect_ex(("127.0.0.1", p)) == 0
    finally:
        s.close()


def _host(h: str, port: int) -> str:
    t = time.time()
    try:
        socket.create_connection((h, port), timeout=5).close()
        return f"ok ({int((time.time() - t) * 1000)} ms)"
    except Exception as e:  # noqa: BLE001
        return f"FALHOU ({type(e).__name__})"


def cmd_pacotes() -> str:
    out = []
    for p in PKGS:
        v = _ver(p)
        flag = ""
        if p == "edge-tts" and v and int(v.split(".")[0]) < 7:
            flag = "  ⚠ ANTIGO: causa erro 403 na voz; atualize"
        out.append(f"{'✓' if v else '✗'} {p:16} {v or 'NÃO INSTALADO'}{flag}")
    return "\n".join(out)


def cmd_rede() -> str:
    return "\n".join(f"{n:28} {_host(h, p)}" for h, p, n in HOSTS)


def cmd_chaves() -> str:
    from .config import KEY_NAMES
    return "\n".join(f"{'✓' if get_keys([k]) else '·'} {k}" + (f" ({len(get_keys([k]))})" if len(get_keys([k])) > 1 else "") for k in KEY_NAMES)


def cmd_mcp(app) -> str:
    st = getattr(app.mcp, "status", {}) or {}
    if not st:
        return "Nenhum servidor MCP ativo."
    return "\n".join(f"{n}: {json.dumps(v, ensure_ascii=False, default=str)[:200]}" for n, v in st.items())


def scan_logs() -> tuple[str, list[str]]:
    from . import system
    text = system.tail_log(400) or ""
    errs = {}
    for m in re.finditer(r"^(\w[\w.]*(?:Error|Exception|Exit)): (.{0,140})", text, re.M):
        k = m.group(1) + ": " + redact(m.group(2), 100)
        errs[k] = errs.get(k, 0) + 1
    noise = sum(v for k, v in errs.items() if "ConnectionResetError" in k or "ConnectionAbortedError" in k)
    notes = []
    if noise:
        notes.append(f"{noise}x ConnectionResetError/Aborted do Windows (ruído inofensivo do asyncio).")
    top = sorted(((v, k) for k, v in errs.items() if "ConnectionReset" not in k and "ConnectionAborted" not in k), reverse=True)[:10]
    return "\n".join(f"{v:4}x {k}" for v, k in top) or "nenhum erro relevante nas últimas linhas", notes


async def scan(app, with_llm: bool = False) -> dict:
    """Roda a varredura. Devolve {'text': relatório, 'file': nome, 'problems': [...]}"""
    import asyncio
    problems: list[str] = []
    L: list[str] = []

    def sec(t: str) -> None:
        L.append(f"\n## {t}")

    from . import __version__
    L.append(f"# Relatório de varredura da Flora — {time.strftime('%d/%m/%Y %H:%M:%S')}")
    sec("Sistema")
    L.append(f"Flora {__version__} · {platform.platform()} · Python {sys.version.split()[0]} · pasta {redact(str(ROOT))}")
    try:
        du = shutil.disk_usage(str(DATA))
        L.append(f"Disco livre: {du.free // 2**30} GB" + ("  ⚠ pouco espaço" if du.free < 2**30 else ""))
        if du.free < 2**30:
            problems.append("Pouco espaço em disco.")
    except OSError:
        pass
    try:
        import psutil
        L.append(f"RAM livre: {psutil.virtual_memory().available // 2**20} MB · CPU {psutil.cpu_percent(interval=0.3)}%")
    except Exception:  # noqa: BLE001
        pass

    sec("Pacotes")
    pk = cmd_pacotes()
    L.append(pk)
    for ln in pk.splitlines():
        if "✗" in ln and any(x in ln for x in ("fastapi", "uvicorn", "requests", "edge-tts", "miniaudio", "numpy", "mcp ")):
            problems.append("Pacote essencial faltando: " + ln[2:].split()[0])
        if "ANTIGO" in ln:
            problems.append("edge-tts antigo (voz principal falha com 403). Atualize: pip install -U edge-tts")

    sec("Configuração e chaves")
    keys = cmd_chaves()
    L.append(keys)
    if not get_keys(["GROQ_API_KEY"]) and not get_keys(["GEMINI_API_KEY"]) and not get_keys(["OPENROUTER_API_KEY"]) and not get_keys(["NVIDIA_API_KEY"]):
        problems.append("Nenhuma chave de IA configurada (Groq/Gemini/OpenRouter/NVIDIA). Sem ela a Flora não responde.")
    for f in ("config.json", "persona.json", "people.json"):
        p = DATA / f
        if p.exists():
            try:
                json.loads(p.read_text(encoding="utf-8"))
            except ValueError as e:
                problems.append(f"{f} está corrompido: {e}")
                L.append(f"⚠ {f} corrompido")

    sec("Voz (fala e escuta)")
    from .providers import stt, tts
    L.append(f"voz ligada: {cfg.get('tts.enabled', True)} · cadeia: {cfg.get('tts.chain')} · última voz usada: {tts.last_engine or '-'} · último erro: {redact(str(tts.last_error or '-'), 200)}")
    L.append(f"motores disponíveis: {tts.available()}")
    L.append(f"player: último backend {getattr(app.player, 'last_backend', '') or '-'}, último aviso: {redact(getattr(app.player, 'last_error', '') or '-', 200)}")
    if tts.last_error:
        problems.append("A voz teve erro recentemente: " + redact(str(tts.last_error), 160))
    try:
        import sounddevice as sd
        devs = sd.query_devices()
        ins = [d["name"] for d in devs if d["max_input_channels"] > 0]
        outs = [d["name"] for d in devs if d["max_output_channels"] > 0]
        L.append(f"microfones: {len(ins)} · saídas de áudio: {len(outs)}")
        if not ins:
            problems.append("Nenhum microfone encontrado.")
        if not outs:
            problems.append("Nenhuma saída de áudio encontrada.")
    except Exception as e:  # noqa: BLE001
        L.append(f"sounddevice indisponível: {type(e).__name__}")
        problems.append("sounddevice não funciona: escuta por microfone fica indisponível.")
    L.append(f"escuta rodando: {bool(app.voice and app.voice.running)} · chaves STT (Groq): {len(get_keys(['GROQ_API_KEY']))}")

    sec("MCP")
    L.append(cmd_mcp(app))
    for n, v in (getattr(app.mcp, "status", {}) or {}).items():
        s = json.dumps(v, default=str).lower()
        if "erro" in s or "error" in s or "falh" in s:
            problems.append(f"MCP '{n}' com erro.")

    sec("Portas")
    port = cfg.get("web.port", 8787)
    L.append(f"servidor Flora {port}: {'ouvindo' if _port(port) else 'FECHADA'} · coletor 8788: {'ouvindo' if _port(8788) else 'desligado'} · HomeKit {cfg.get('homekit.port', 51826)}: {'ouvindo' if _port(cfg.get('homekit.port', 51826)) else 'desligado'}")
    hk = app.homekit.info() if hasattr(app, "homekit") else {}
    if cfg.get("homekit.enabled") and not hk.get("running"):
        problems.append("HomeKit está ligado nas configurações mas a ponte não subiu: " + str(hk.get("error", "")))

    sec("Rede")
    res = await asyncio.to_thread(cmd_rede)
    L.append(res)
    for ln in res.splitlines():
        if "FALHOU" in ln:
            problems.append("Sem conexão com: " + ln.split("  ")[0].strip())

    sec("Logs recentes")
    top, notes = scan_logs()
    L.append(top)
    L += notes
    ev = [e for e in app.bus.history if e.get("type") == "log" and e.get("level") in ("warn", "error")][-15:]
    for e in ev:
        L.append(f"[{e['level']}] {redact(e.get('text', ''), 220)}")
    if "Traceback" in top or "Error" in top and "nenhum" not in top:
        problems.append("Há erros nos logs (veja a seção Logs recentes).")

    if with_llm:
        sec("Teste da IA")
        try:
            t = time.time()
            r = await asyncio.to_thread(lambda: app.llm.chat([{"role": "user", "content": "Responda só: ok"}], max_tokens=8))
            L.append(f"resposta em {time.time() - t:.1f}s: {redact(str(r), 60)}")
        except Exception as e:  # noqa: BLE001
            L.append(f"FALHOU: {redact(str(e), 300)}")
            problems.append("Nenhum provedor de IA respondeu: " + redact(str(e), 200))

    sec("Resumo dos problemas")
    L.append("\n".join(f"{i}. {p}" for i, p in enumerate(problems, 1)) or "Nenhum problema encontrado 🎉")
    text = "\n".join(L)
    fn = f"flora-report-{time.strftime('%Y%m%d-%H%M%S')}.txt"
    (REPORTS / fn).write_text(redact_report(text), encoding="utf-8")
    for old in sorted(REPORTS.glob("flora-report-*.txt"))[:-10]:
        old.unlink(missing_ok=True)
    return {"text": redact_report(text), "file": fn, "problems": problems}


def redact_report(t: str) -> str:
    """Passada final: nenhum segredo, e-mail ou usuário do Windows no arquivo que você vai enviar."""
    out = []
    for ln in t.splitlines():
        out.append(redact(ln, 600))
    return "\n".join(out)


def run_shell(cmd: str, timeout: int = 60) -> str:
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(f"{time.strftime('%F %T')} $ {redact(cmd, 300)}\n")
    if os.name == "nt":
        args = ["powershell", "-NoProfile", "-NonInteractive", "-Command", cmd]
        kw = {"creationflags": 0x08000000}
    else:
        args = ["bash", "-lc", cmd]
        kw = {}
    try:
        p = subprocess.run(args, capture_output=True, timeout=timeout, cwd=str(ROOT), **kw)
    except subprocess.TimeoutExpired:
        return f"(tempo esgotado: {timeout}s)"
    out = (p.stdout + p.stderr).decode("utf-8", "replace")
    if len(out) > 20000:
        out = out[:20000] + "\n…(cortado)"
    return (out or "(sem saída)") + (f"\n[código de saída {p.returncode}]" if p.returncode else "")


async def run(app, line: str) -> dict:
    import asyncio
    line = line.strip()
    if not line:
        return {"out": ""}
    if line.startswith("!"):
        if not cfg.get("console.shell", False):
            return {"out": "O shell está desligado. Ligue 'Permitir shell' no Console (só vale neste PC)."}
        return {"out": await asyncio.to_thread(run_shell, line[1:].strip())}
    name, *rest = line.split()
    name = name.lower().lstrip("/")
    if name in ("ajuda", "help", "?"):
        return {"out": HELP}
    if name in ("varredura", "scan", "doctor"):
        r = await scan(app, "--llm" in rest)
        head = f"Varredura concluída. {len(r['problems'])} problema(s). Relatório salvo: {r['file']} (botão 'Baixar relatório').\n\n"
        return {"out": head + r["text"], "report": r["file"]}
    if name in ("relatorio", "relatório", "report"):
        fs = sorted(REPORTS.glob("flora-report-*.txt"))
        return {"out": fs[-1].read_text(encoding="utf-8") if fs else "Nenhum relatório ainda. Rode: varredura", "report": fs[-1].name if fs else None}
    if name == "status":
        from . import __version__
        return {"out": f"Flora {__version__}\nIA: {len(get_keys(['GROQ_API_KEY']))} chave(s) Groq · voz: {cfg.get('tts.enabled', True)} · escuta: {bool(app.voice and app.voice.running)}\nMCP: {len(getattr(app.mcp, 'status', {}) or {})} servidor(es)\nHomeKit: {app.homekit.running}"}
    if name == "logs":
        from . import system
        n = int(rest[0]) if rest and rest[0].isdigit() else 60
        return {"out": redact_report(system.tail_log(n) or "(log vazio)")}
    if name == "pacotes":
        return {"out": cmd_pacotes()}
    if name == "mcp":
        return {"out": cmd_mcp(app)}
    if name == "rede":
        return {"out": await asyncio.to_thread(cmd_rede)}
    if name == "chaves":
        return {"out": cmd_chaves()}
    if name in ("limpar", "clear", "cls"):
        return {"out": "", "clear": True}
    return {"out": f"Comando desconhecido: {name}. Digite 'ajuda'. (Para o shell do PC use ! na frente, ex.: !ipconfig)"}
