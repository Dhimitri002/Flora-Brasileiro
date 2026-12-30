"""Habilidades extras (estilo Jarvis). Cada uma avisa em português se faltar uma biblioteca opcional."""
from __future__ import annotations

import os
import random
import re
import subprocess
import threading
import time
import xml.etree.ElementTree as ET
from pathlib import Path

import requests

from ..config import DATA, cfg

IS_WIN = os.name == "nt"
NOWIN = 0x08000000 if IS_WIN else 0


def _need(pkg: str) -> str:
    return f"Falta a biblioteca '{pkg}'. Rode o instalador e marque 'Extras' (ou: pip install {pkg})."


def _ps(cmd: str, timeout: int = 20) -> str:
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", cmd], capture_output=True, text=True,
                       timeout=timeout, creationflags=NOWIN)
    return (r.stdout or r.stderr or "").strip()


# ------------------------------------------------------------- documentos
def read_document(path: str) -> str:
    p = Path(os.path.expandvars(os.path.expanduser(path)))
    if not p.exists():
        return "Arquivo não encontrado."
    ext = p.suffix.lower()
    try:
        if ext == ".pdf":
            from pypdf import PdfReader
            r = PdfReader(str(p))
            return "\n".join((pg.extract_text() or "") for pg in r.pages[:25])[:6000] or "(PDF sem texto: pode ser imagem escaneada)"
        if ext == ".docx":
            import docx
            return "\n".join(par.text for par in docx.Document(str(p)).paragraphs)[:6000]
        if ext in (".xlsx", ".xlsm"):
            import openpyxl
            wb = openpyxl.load_workbook(str(p), read_only=True, data_only=True)
            out = []
            for ws in wb.worksheets[:3]:
                out.append(f"## {ws.title}")
                for i, row in enumerate(ws.iter_rows(values_only=True)):
                    if i >= 40:
                        break
                    out.append(" | ".join("" if c is None else str(c) for c in row))
            return "\n".join(out)[:6000]
        return p.read_text(encoding="utf-8", errors="replace")[:6000]
    except ImportError as e:
        return _need({"pypdf": "pypdf", "docx": "python-docx", "openpyxl": "openpyxl"}.get(e.name or "", e.name or "?"))
    except Exception as e:  # noqa: BLE001
        return f"Não consegui ler: {e}"


# -------------------------------------------------------------- notícias RSS
def rss_news(topic: str = "", feed: str = "", limit: int = 6) -> str:
    url = feed or (f"https://news.google.com/rss/search?q={requests.utils.quote(topic)}&hl=pt-BR&gl=BR&ceid=BR:pt-419" if topic
                   else "https://news.google.com/rss?hl=pt-BR&gl=BR&ceid=BR:pt-419")
    r = requests.get(url, timeout=15, headers={"User-Agent": "Mozilla/5.0 Flora"})
    r.raise_for_status()
    root = ET.fromstring(r.content)
    items = root.findall(".//item")[: int(limit)] or root.findall(".//{http://www.w3.org/2005/Atom}entry")[: int(limit)]
    out = []
    for it in items:
        title = (it.findtext("title") or it.findtext("{http://www.w3.org/2005/Atom}title") or "").strip()
        src = (it.findtext("source") or "").strip()
        out.append(f"- {title}" + (f" ({src})" if src else ""))
    return "\n".join(out) or "Nada encontrado."


def youtube_transcript(url: str, lang: str = "pt") -> str:
    m = re.search(r"(?:v=|youtu\.be/|shorts/)([\w\-]{11})", url)
    if not m:
        return "Não entendi o link do YouTube."
    try:
        from youtube_transcript_api import YouTubeTranscriptApi
    except ImportError:
        return _need("youtube-transcript-api")
    try:
        api = YouTubeTranscriptApi()
        data = api.fetch(m.group(1), languages=[lang, "pt", "en"]) if hasattr(api, "fetch") else YouTubeTranscriptApi.get_transcript(m.group(1), languages=[lang, "pt", "en"])
        parts = [getattr(s, "text", None) or s.get("text", "") for s in data]
        return " ".join(parts)[:6000]
    except Exception as e:  # noqa: BLE001
        return f"Esse vídeo não tem legenda disponível ({type(e).__name__})."


def summarize_url(app, url: str) -> str:
    from . import web
    text = web.fetch_page(url) if hasattr(web, "fetch_page") else ""
    if not text:
        return "Não consegui abrir a página."
    return app.llm.chat([{"role": "system", "content": "Resuma o texto em português em até 6 tópicos curtos, sem enrolação."},
                         {"role": "user", "content": text[:9000]}], temperature=0.2, max_tokens=500)


# ---------------------------------------------------------------- utilidades
def convert_units(value: float, from_unit: str, to_unit: str) -> str:
    try:
        import pint
    except ImportError:
        return _need("pint")
    try:
        ureg = pint.UnitRegistry()
        q = ureg.Quantity(float(value), from_unit).to(to_unit)
        return f"{value} {from_unit} = {q.magnitude:.6g} {to_unit}"
    except Exception as e:  # noqa: BLE001
        return f"Não consegui converter ({e})."


def qr_code(app, text: str) -> str:
    try:
        import segno
    except ImportError:
        return _need("segno")
    d = DATA / "images"
    d.mkdir(parents=True, exist_ok=True)
    name = f"flora_qr_{int(time.time())}.png"
    segno.make(text).save(str(d / name), scale=10, border=3)
    app.bus.emit("image", file=name, url=f"/images/{name}", prompt="QR code")
    return f"QR code gerado ({name})."


def set_brightness(percent: int) -> str:
    try:
        import screen_brightness_control as sbc
    except ImportError:
        return _need("screen-brightness-control")
    sbc.set_brightness(max(0, min(100, int(percent))))
    return f"Brilho em {int(percent)}%."


def notify(title: str, text: str = "") -> str:
    if not IS_WIN:
        return "Notificações só no Windows."
    esc = lambda s: s.replace("'", "''")[:200]  # noqa: E731
    _ps("Add-Type -AssemblyName System.Windows.Forms;$n=New-Object System.Windows.Forms.NotifyIcon;"
        "$n.Icon=[System.Drawing.SystemIcons]::Information;$n.Visible=$true;"
        f"$n.ShowBalloonTip(6000,'{esc(title)}','{esc(text)}',[System.Windows.Forms.ToolTipIcon]::Info);Start-Sleep -Seconds 7;$n.Dispose()", 15)
    return "Notificação enviada."


def kill_process(name: str) -> str:
    import psutil
    n = name.lower().removesuffix(".exe")
    if n in ("system", "csrss", "wininit", "winlogon", "services", "lsass", "svchost", "explorer", "python", "pythonw"):
        return "Esse processo é protegido."
    killed = 0
    for p in psutil.process_iter(["name"]):
        if (p.info["name"] or "").lower().removesuffix(".exe") == n:
            try:
                p.terminate()
                killed += 1
            except Exception:  # noqa: BLE001
                pass
    return f"Encerrei {killed} processo(s) '{name}'." if killed else "Nenhum processo com esse nome."


def battery_disks() -> str:
    import psutil
    out = []
    b = psutil.sensors_battery()
    if b:
        out.append(f"Bateria: {int(b.percent)}%" + (" (carregando)" if b.power_plugged else " (na bateria)"))
    for part in psutil.disk_partitions(all=False)[:6]:
        try:
            u = psutil.disk_usage(part.mountpoint)
            out.append(f"Disco {part.device}: {u.free // 2**30} GB livres de {u.total // 2**30} GB")
        except OSError:
            pass
    return "\n".join(out) or "Sem informações."


def network_info() -> str:
    from .. import system
    ips = system.lan_ips()
    return "IPs na rede: " + (", ".join(f"{i['ip']} ({i['iface']})" for i in ips) or "nenhum")


def roll_dice(sides: int = 6, count: int = 1) -> str:
    n = max(1, min(int(count), 20))
    s = max(2, int(sides))
    rolls = [random.randint(1, s) for _ in range(n)]
    return f"Rolei {n}d{s}: {rolls}" + (f" (total {sum(rolls)})" if n > 1 else "")


def flip_coin() -> str:
    return random.choice(["Cara!", "Coroa!"])


def choose(options: str) -> str:
    opts = [o.strip() for o in re.split(r"[,;|\n]| ou ", options) if o.strip()]
    return random.choice(opts) if opts else "Me dê as opções separadas por vírgula."


def timezone_now(place: str) -> str:
    from datetime import datetime
    try:
        from zoneinfo import ZoneInfo
    except ImportError:
        return "zoneinfo indisponível."
    zones = {"tokyo": "Asia/Tokyo", "toquio": "Asia/Tokyo", "japao": "Asia/Tokyo", "londres": "Europe/London", "nova york": "America/New_York",
             "new york": "America/New_York", "los angeles": "America/Los_Angeles", "paris": "Europe/Paris", "lisboa": "Europe/Lisbon",
             "portugal": "Europe/Lisbon", "sao paulo": "America/Sao_Paulo", "brasilia": "America/Sao_Paulo", "bahia": "America/Bahia",
             "berlim": "Europe/Berlin", "dubai": "Asia/Dubai", "pequim": "Asia/Shanghai", "china": "Asia/Shanghai", "sydney": "Australia/Sydney",
             "madri": "Europe/Madrid", "roma": "Europe/Rome", "moscou": "Europe/Moscow", "mexico": "America/Mexico_City", "seul": "Asia/Seoul"}
    key = re.sub(r"[^a-z ]", "", place.lower().replace("ã", "a").replace("é", "e").replace("ó", "o").replace("í", "i").replace("ô", "o"))
    zid = zones.get(key.strip()) or place
    try:
        return f"Em {place} são {datetime.now(ZoneInfo(zid)):%H:%M de %d/%m} ({zid})."
    except Exception:  # noqa: BLE001
        return f"Não conheço o fuso de '{place}'. Tente o formato Continente/Cidade (ex. Asia/Tokyo). Se falhar no Windows, instale 'tzdata'."


def open_path(path: str) -> str:
    p = Path(os.path.expandvars(os.path.expanduser(path)))
    if not p.exists():
        return "Não encontrei esse caminho."
    if IS_WIN:
        os.startfile(str(p))  # type: ignore[attr-defined]  # noqa: S606
    else:
        subprocess.Popen(["xdg-open", str(p)])
    return f"Abri {p.name}."


def start_timer(app, seconds: float, label: str = "Tempo!") -> str:
    def fire() -> None:
        app.bus.emit("message", role="assistant", text=f"Timer: {label}", source="reminder", conv="main")
        app.bus.emit("toast", level="info", text=f"Timer: {label}")
        if app.loop:
            import asyncio
            asyncio.run_coroutine_threadsafe(app.speak(f"{label}"), app.loop)
    threading.Timer(float(seconds), fire).start()
    s = int(float(seconds))
    return f"Timer de {s // 60} min {s % 60} s iniciado."


def download_video(url: str, audio_only: bool = False) -> str:
    try:
        import yt_dlp
    except ImportError:
        return _need("yt-dlp")
    out = Path.home() / "Downloads" / "Flora"
    out.mkdir(parents=True, exist_ok=True)
    opts = {"outtmpl": str(out / "%(title).80s.%(ext)s"), "quiet": True, "noplaylist": True}
    if audio_only:
        opts["format"] = "bestaudio/best"
    with yt_dlp.YoutubeDL(opts) as y:
        info = y.extract_info(url, download=True)
    return f"Baixei '{info.get('title', 'vídeo')}' em {out}."


def register(reg) -> None:
    app = reg.app

    def R(name, desc, params, fn, **kw):
        reg.register(name, desc, params, **kw)(fn)

    R("read_document", "lê o texto de um PDF, Word, Excel ou arquivo de texto", {"path": "caminho do arquivo"}, read_document, group="documentos", owner_only=True)
    R("rss_news", "últimas manchetes (sem tópico: Brasil; com tópico: busca no Google Notícias)", {"topic": "(opcional) assunto", "limit": "quantidade"}, rss_news, group="web")
    R("youtube_transcript", "pega a legenda/transcrição de um vídeo do YouTube", {"url": "link do vídeo"}, youtube_transcript, group="web")
    R("summarize_url", "abre uma página e resume em tópicos", {"url": "link"}, lambda url: summarize_url(app, url), group="web")
    R("convert_units", "converte unidades (km para milhas, kg para libras, celsius para fahrenheit...)",
      {"value": "número", "from_unit": "unidade de origem em inglês (km, pound, degC)", "to_unit": "unidade de destino"}, convert_units, group="utilidades")
    R("qr_code", "gera um QR code de um texto ou link", {"text": "conteúdo"}, lambda text: qr_code(app, text), group="utilidades")
    R("set_brightness", "ajusta o brilho da tela (0 a 100)", {"percent": "0-100"}, set_brightness, group="pc", owner_only=True)
    R("notify", "mostra uma notificação do Windows", {"title": "título", "text": "texto"}, notify, group="pc", owner_only=True)
    R("kill_process", "encerra um programa pelo nome do processo", {"name": "ex. chrome"}, kill_process, group="pc", owner_only=True, risk="ask")
    R("battery_disks", "bateria e espaço livre dos discos", {}, battery_disks, group="pc")
    R("network_info", "IPs do PC na rede local", {}, network_info, group="pc")
    R("roll_dice", "rola dados", {"sides": "lados (6)", "count": "quantidade"}, roll_dice, group="diversão")
    R("flip_coin", "cara ou coroa", {}, flip_coin, group="diversão")
    R("choose", "escolhe uma opção ao acaso", {"options": "opções separadas por vírgula"}, choose, group="diversão")
    R("timezone_now", "que horas são em outra cidade/país", {"place": "cidade ou país"}, timezone_now, group="utilidades")
    R("open_path", "abre um arquivo ou pasta no programa padrão", {"path": "caminho"}, open_path, group="pc", owner_only=True, risk="ask")
    R("start_timer", "cronômetro/timer que fala quando acaba", {"seconds": "segundos", "label": "o que avisar"}, lambda seconds, label="Tempo!": start_timer(app, seconds, label), group="geral", owner_only=True)
    R("download_video", "baixa um vídeo ou áudio (YouTube e outros) para Downloads/Flora", {"url": "link", "audio_only": "true para só áudio"}, download_video, group="web", owner_only=True, risk="ask")
