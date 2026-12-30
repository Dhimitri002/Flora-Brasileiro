"""Habilidades extras estilo Jarvis (todas gratuitas, sem chave): hora, cálculo, clima, cotações,
volume, área de transferência, print, YouTube, alarmes, notas, tarefas, rotinas, resumo do dia,
tradução, janelas, busca de arquivos, download, ping, mouse, bloquear/desligar o PC."""
from __future__ import annotations

import ast
import asyncio
import datetime as dt
import json
import operator
import os
import platform
import re
import subprocess
import threading
import urllib.parse
from pathlib import Path

import requests

from ..config import DATA, cfg
from .registry import Ctx

IS_WIN = platform.system() == "Windows"
NOWIN = 0x08000000 if IS_WIN else 0
UA = {"User-Agent": "Flora/1.0"}


def _jload(name: str, default):
    from ..config import read_json
    r = read_json(DATA / name, None)
    return default if r is None else r


def _jsave(name: str, obj) -> None:
    from ..config import write_json
    write_json(DATA / name, obj, 1)


# ---------------------------------------------------------------- cálculo seguro
_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
        ast.Pow: operator.pow, ast.Mod: operator.mod, ast.USub: operator.neg, ast.UAdd: operator.pos,
        ast.FloorDiv: operator.floordiv}


def _ev(n):
    if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
        return n.value
    if isinstance(n, ast.BinOp) and type(n.op) in _OPS:
        a, b = _ev(n.left), _ev(n.right)
        if isinstance(n.op, ast.Pow) and abs(b) > 100:
            raise ValueError("expoente grande demais")
        return _OPS[type(n.op)](a, b)
    if isinstance(n, ast.UnaryOp) and type(n.op) in _OPS:
        return _OPS[type(n.op)](_ev(n.operand))
    raise ValueError("expressão não permitida")


def calculate(expression: str) -> str:
    e = expression.lower().replace("x", "*").replace("^", "**").replace(",", ".").replace("%", "/100")
    e = re.sub(r"\s+", "", e)
    r = _ev(ast.parse(e, mode="eval").body)
    return f"{expression} = {round(r, 6):g}"


# ---------------------------------------------------------------- clima e mercado
_WCODE = {0: "céu limpo", 1: "quase limpo", 2: "parcialmente nublado", 3: "nublado", 45: "neblina", 48: "neblina",
          51: "garoa", 53: "garoa", 55: "garoa forte", 61: "chuva fraca", 63: "chuva", 65: "chuva forte",
          80: "pancadas de chuva", 81: "pancadas de chuva", 82: "pancadas fortes", 95: "tempestade", 96: "tempestade com granizo", 99: "tempestade com granizo"}


def weather(city: str = "") -> str:
    city = (city or cfg.get("location.city", "")).strip()
    if not city:
        return "Não sei a cidade. Diga a cidade ou defina em Sistema > localização."
    g = requests.get("https://geocoding-api.open-meteo.com/v1/search",
                     params={"name": city, "count": 1, "language": "pt"}, headers=UA, timeout=15).json()
    if not g.get("results"):
        return f"Não achei a cidade '{city}'."
    r = g["results"][0]
    w = requests.get("https://api.open-meteo.com/v1/forecast", headers=UA, timeout=15, params={
        "latitude": r["latitude"], "longitude": r["longitude"], "timezone": "auto", "forecast_days": 2,
        "current": "temperature_2m,apparent_temperature,relative_humidity_2m,weather_code,wind_speed_10m",
        "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max"}).json()
    c, d = w["current"], w["daily"]
    return (f"{r['name']}: {c['temperature_2m']:.0f}°C (sensação {c['apparent_temperature']:.0f}°C), "
            f"{_WCODE.get(c['weather_code'], 'tempo variável')}, umidade {c['relative_humidity_2m']}%. "
            f"Hoje {d['temperature_2m_min'][0]:.0f}–{d['temperature_2m_max'][0]:.0f}°C, chuva {d['precipitation_probability_max'][0]}%. "
            f"Amanhã {d['temperature_2m_min'][1]:.0f}–{d['temperature_2m_max'][1]:.0f}°C, chuva {d['precipitation_probability_max'][1]}%.")


def market_price(asset: str = "dolar") -> str:
    a = asset.lower().replace("ó", "o")
    if a in ("dolar", "usd"):
        v = requests.get("https://api.frankfurter.app/latest", params={"from": "USD", "to": "BRL"}, timeout=15).json()["rates"]["BRL"]
        return f"1 dólar = R$ {v:.2f}"
    if a in ("euro", "eur"):
        v = requests.get("https://api.frankfurter.app/latest", params={"from": "EUR", "to": "BRL"}, timeout=15).json()["rates"]["BRL"]
        return f"1 euro = R$ {v:.2f}"
    ids = {"bitcoin": "bitcoin", "btc": "bitcoin", "ethereum": "ethereum", "eth": "ethereum"}
    cid = ids.get(a)
    if not cid:
        return "Só sei dólar, euro, bitcoin e ethereum."
    j = requests.get("https://api.coingecko.com/api/v3/simple/price", params={"ids": cid, "vs_currencies": "brl,usd"}, timeout=15).json()[cid]
    return f"1 {cid} = R$ {j['brl']:,.0f} (US$ {j['usd']:,.0f})".replace(",", ".")


# ---------------------------------------------------------------- PC
def get_time() -> str:
    n = dt.datetime.now()
    dias = ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"]
    return f"{dias[n.weekday()]}-feira, {n:%d/%m/%Y}, {n:%H:%M}" if n.weekday() < 5 else f"{dias[n.weekday()]}, {n:%d/%m/%Y}, {n:%H:%M}"


def set_volume(percent: int) -> str:
    p = max(0, min(100, int(percent)))
    try:
        from pycaw.pycaw import AudioUtilities
        dev = AudioUtilities.GetSpeakers()
        ev = getattr(dev, "EndpointVolume", None)
        if ev is None:  # pycaw antigo
            from comtypes import CLSCTX_ALL
            from pycaw.pycaw import IAudioEndpointVolume
            from ctypes import POINTER, cast
            ev = cast(dev.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None), POINTER(IAudioEndpointVolume))
        ev.SetMasterVolumeLevelScalar(p / 100, None)
        return f"Volume em {p}%."
    except Exception:  # noqa: BLE001
        import pyautogui
        for _ in range(50):
            pyautogui.press("volumedown")
        for _ in range(p // 2):
            pyautogui.press("volumeup")
        return f"Volume ajustado para cerca de {p}%."


def _ps(cmd: str, stdin: str | None = None) -> str:
    r = subprocess.run(["powershell", "-NoProfile", "-Command", cmd], input=stdin, capture_output=True, text=True,
                       encoding="utf-8", timeout=20, creationflags=NOWIN)
    return (r.stdout or r.stderr or "").strip()


def clipboard_read() -> str:
    if IS_WIN:
        return (_ps("Get-Clipboard -Raw") or "(vazio)")[:3000]
    import pyperclip
    return pyperclip.paste()[:3000] or "(vazio)"


def clipboard_write(text: str) -> str:
    if IS_WIN:
        _ps("$input | Set-Clipboard", stdin=text)
    else:
        import pyperclip
        pyperclip.copy(text)
    return "Copiei para a área de transferência."


def screenshot_save() -> str:
    import mss
    from PIL import Image
    folder = Path.home() / "Pictures" / "Flora"
    folder.mkdir(parents=True, exist_ok=True)
    f = folder / f"print_{dt.datetime.now():%Y%m%d_%H%M%S}.png"
    with mss.mss() as s:
        shot = s.grab(s.monitors[0])
        Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX").save(f)
    return f"Print salvo em {f}"


def youtube_play(query: str) -> str:
    import webbrowser
    try:
        h = requests.get("https://www.youtube.com/results", params={"search_query": query}, headers={**UA, "Accept-Language": "pt-BR"}, timeout=15).text
        ids = re.findall(r'"videoId":"([\w-]{11})"', h)
        if ids:
            webbrowser.open("https://www.youtube.com/watch?v=" + ids[0])
            return f"Abri no YouTube: {query}"
    except requests.RequestException:
        pass
    webbrowser.open("https://www.youtube.com/results?search_query=" + urllib.parse.quote(query))
    return f"Abri a busca do YouTube por {query}"


def lock_pc() -> str:
    if IS_WIN:
        import ctypes
        ctypes.windll.user32.LockWorkStation()
        return "PC bloqueado."
    return "Só no Windows."


def sleep_pc() -> str:
    subprocess.Popen("rundll32.exe powrprof.dll,SetSuspendState 0,1,0", shell=True, creationflags=NOWIN)
    return "Suspendendo o PC."


def shutdown_pc(minutes: float = 1) -> str:
    subprocess.run(["shutdown", "/s", "/t", str(int(float(minutes) * 60))], creationflags=NOWIN)
    return f"PC desliga em {minutes} min (cancele com cancel_shutdown)."


def cancel_shutdown() -> str:
    subprocess.run(["shutdown", "/a"], creationflags=NOWIN)
    return "Desligamento cancelado."


def window_focus(title: str) -> str:
    import pygetwindow as gw
    ws = [w for w in gw.getAllWindows() if title.lower() in (w.title or "").lower()]
    if not ws:
        return f"Nenhuma janela com '{title}'."
    w = ws[0]
    if w.isMinimized:
        w.restore()
    w.activate()
    return f"Foquei em: {w.title}"


def find_files(query: str, folder: str = "") -> str:
    roots = [Path(folder).expanduser()] if folder else [Path.home() / x for x in ("Desktop", "Documents", "Downloads", "Pictures")]
    out = []
    q = query.lower()
    for r in roots:
        if not r.exists():
            continue
        for i, p in enumerate(r.rglob("*")):
            if i > 40000 or len(out) >= 25:
                break
            if q in p.name.lower():
                out.append(str(p))
    return "\n".join(out) or "Nada encontrado."


def download_file(url: str, name: str = "") -> str:
    r = requests.get(url, headers=UA, timeout=60, stream=True)
    r.raise_for_status()
    fn = re.sub(r'[\\/:*?"<>|]', "_", name or Path(urllib.parse.urlparse(url).path).name or "download.bin")
    dest = Path.home() / "Downloads" / fn
    n = 0
    with open(dest, "wb") as f:
        for ch in r.iter_content(65536):
            n += len(ch)
            if n > 200 * 2**20:
                raise RuntimeError("arquivo maior que 200 MB")
            f.write(ch)
    return f"Baixado em {dest} ({n // 1024} KB)"


def ping_host(host: str) -> str:
    if not re.fullmatch(r"[\w.\-]{1,80}", host):
        return "Host inválido."
    flag = "-n" if IS_WIN else "-c"
    r = subprocess.run(["ping", flag, "3", host], capture_output=True, text=True, timeout=30, creationflags=NOWIN)
    return (r.stdout or r.stderr)[-400:]


def mouse_click(x: int, y: int, button: str = "left") -> str:
    import pyautogui
    pyautogui.click(int(x), int(y), button=button if button in ("left", "right", "middle") else "left")
    return f"Cliquei em ({x},{y})."


def scroll_screen(amount: int) -> str:
    import pyautogui
    pyautogui.scroll(int(amount))
    return "Rolei a tela."


# ---------------------------------------------------------------- notas / tarefas
def note_add(text: str) -> str:
    n = _jload("notes.json", [])
    n.append({"t": dt.datetime.now().strftime("%d/%m %H:%M"), "text": text})
    _jsave("notes.json", n)
    return "Anotado."


def note_list() -> str:
    n = _jload("notes.json", [])
    return "\n".join(f"- [{x['t']}] {x['text']}" for x in n[-15:]) or "Nenhuma nota."


def todo_add(text: str) -> str:
    n = _jload("todo.json", [])
    n.append({"text": text, "done": False})
    _jsave("todo.json", n)
    return f"Tarefa adicionada (#{len(n)})."


def todo_list() -> str:
    n = _jload("todo.json", [])
    return "\n".join(f"{i + 1}. [{'x' if x['done'] else ' '}] {x['text']}" for i, x in enumerate(n)) or "Lista vazia."


def todo_done(number: int) -> str:
    n = _jload("todo.json", [])
    i = int(number) - 1
    if not 0 <= i < len(n):
        return "Número inválido."
    n[i]["done"] = True
    _jsave("todo.json", n)
    return f"Tarefa {number} concluída."


def register(reg) -> None:
    app = reg.app

    def R(name, desc, params, fn, **kw):
        reg.register(name, desc, params, **kw)(fn)

    R("get_time", "data e hora atuais", {}, get_time, group="geral")
    R("calculate", "faz uma conta matemática", {"expression": "expressão, ex. 12*(3+4)"}, calculate, group="geral")
    R("weather", "clima agora e previsão de hoje/amanhã", {"city": "(opcional) cidade"}, weather, group="info")
    R("market_price", "cotação de dólar, euro, bitcoin ou ethereum", {"asset": "dolar|euro|bitcoin|ethereum"}, market_price, group="info")
    R("set_volume", "define o volume do PC de 0 a 100", {"percent": "0 a 100"}, set_volume, group="pc", owner_only=True)
    R("clipboard_read", "lê o que está copiado", {}, clipboard_read, group="pc", owner_only=True)
    R("clipboard_write", "copia um texto para a área de transferência", {"text": "texto"}, clipboard_write, group="pc", owner_only=True)
    R("screenshot_save", "salva um print da tela em Imagens/Flora", {}, screenshot_save, group="pc", owner_only=True)
    R("youtube_play", "abre o primeiro vídeo do YouTube para uma busca", {"query": "o que tocar/assistir"}, youtube_play, group="pc", owner_only=True)
    R("lock_pc", "bloqueia o PC", {}, lock_pc, group="pc", owner_only=True, risk="ask")
    R("sleep_pc", "suspende o PC", {}, sleep_pc, group="pc", owner_only=True, risk="ask")
    R("shutdown_pc", "desliga o PC depois de N minutos", {"minutes": "minutos"}, shutdown_pc, group="pc", owner_only=True, risk="ask")
    R("cancel_shutdown", "cancela o desligamento agendado", {}, cancel_shutdown, group="pc", owner_only=True)
    R("window_focus", "traz uma janela aberta para frente pelo título", {"title": "parte do título"}, window_focus, group="pc", owner_only=True)
    R("find_files", "procura arquivos pelo nome (Desktop, Documentos, Downloads, Imagens)", {"query": "parte do nome", "folder": "(opcional) pasta"}, find_files, group="pc", owner_only=True)
    R("download_file", "baixa um arquivo para a pasta Downloads", {"url": "link", "name": "(opcional) nome"}, download_file, group="pc", owner_only=True, risk="ask")
    R("ping_host", "testa conexão com um site/IP", {"host": "endereço"}, ping_host, group="pc", owner_only=True)
    R("mouse_click", "clica numa posição da tela", {"x": "x", "y": "y", "button": "(opcional) left|right"}, mouse_click, group="pc", owner_only=True, risk="ask")
    R("scroll_screen", "rola a tela (positivo sobe, negativo desce)", {"amount": "quantidade"}, scroll_screen, group="pc", owner_only=True)
    R("note_add", "anota uma nota rápida", {"text": "texto"}, note_add, group="produtividade", owner_only=True)
    R("note_list", "lista as últimas notas", {}, note_list, group="produtividade", owner_only=True)
    R("todo_add", "adiciona uma tarefa na lista", {"text": "tarefa"}, todo_add, group="produtividade", owner_only=True)
    R("todo_list", "mostra a lista de tarefas", {}, todo_list, group="produtividade", owner_only=True)
    R("todo_done", "marca uma tarefa como feita", {"number": "número da tarefa"}, todo_done, group="produtividade", owner_only=True)

    # ---- alarme
    def set_alarm(time: str, text: str = "alarme") -> str:
        m = re.match(r"^(\d{1,2})[:h]?(\d{2})?$", time.strip())
        if not m:
            return "Horário inválido, use HH:MM."
        now = dt.datetime.now()
        t = now.replace(hour=int(m[1]) % 24, minute=int(m[2] or 0), second=0, microsecond=0)
        if t <= now:
            t += dt.timedelta(days=1)

        def fire() -> None:
            app.bus.emit("message", role="assistant", text=f"⏰ {text}", source="reminder", conv="main")
            if app.loop:
                asyncio.run_coroutine_threadsafe(app.speak(f"Hora de: {text}"), app.loop)
        th = threading.Timer((t - now).total_seconds(), fire)
        th.daemon = True
        th.start()
        return f"Alarme marcado para {t:%d/%m %H:%M} ({text}). Vale enquanto a Flora estiver aberta."
    R("set_alarm", "alarme falado num horário", {"time": "HH:MM", "text": "(opcional) o que lembrar"}, set_alarm, group="produtividade", owner_only=True)

    # ---- tradução (usa o próprio LLM)
    async def translate(to: str, text: str) -> str:
        out = await asyncio.to_thread(app.llm.chat, [
            {"role": "system", "content": "Traduza o texto. Responda só com a tradução."},
            {"role": "user", "content": f"Idioma de destino: {to}\n\n{text[:3000]}"}], temperature=0.2)
        return out.strip()
    R("translate", "traduz um texto para outro idioma", {"to": "idioma destino", "text": "texto"}, translate, group="geral")

    # ---- rotinas (macros) e resumo do dia
    def routines() -> dict:
        return cfg.get("routines", {})

    async def routine_run(name: str) -> str:
        key = next((k for k in routines() if k.lower() == name.lower().strip()), None)
        if not key:
            return f"Não conheço a rotina '{name}'. Rotinas: {', '.join(routines()) or 'nenhuma'}."
        ctx = Ctx(source="routine", is_owner=True)
        log = []
        for st in routines()[key]:
            if st.get("tool") == "routine_run":      # sem recursão
                continue
            r = await reg.call(str(st.get("tool")), st.get("args") or {}, ctx)
            log.append(f"{st.get('tool')}: {r[:80]}")
        return f"Rotina '{key}' feita.\n" + "\n".join(log)
    R("routine_run", "executa uma rotina salva (sequência de ações), ex. 'jogo', 'foco'", {"name": "nome da rotina"}, routine_run, group="rotinas", owner_only=True)
    R("routine_list", "lista as rotinas salvas", {}, lambda: "\n".join(f"{k}: " + ", ".join(s.get('tool', '?') for s in v) for k, v in routines().items()) or "Nenhuma rotina.", group="rotinas", owner_only=True)

    def routine_save(name: str, steps: str) -> str:
        data = json.loads(steps) if isinstance(steps, str) else steps
        if not isinstance(data, list) or not all(isinstance(s, dict) and s.get("tool") in reg.tools for s in data):
            return 'Formato: [{"tool":"open_app","args":{"name":"discord"}}, ...] com ferramentas existentes.'
        r = dict(routines())
        r[name.strip().lower()] = data
        cfg.set("routines", r)
        return f"Rotina '{name}' salva."
    R("routine_save", "cria/atualiza uma rotina", {"name": "nome", "steps": 'JSON: [{"tool":"..","args":{..}}]'}, routine_save, group="rotinas", owner_only=True, risk="ask")

    async def daily_briefing() -> str:
        ctx = Ctx(source="routine", is_owner=True)
        parts = [f"Agora: {get_time()}"]
        for label, tool, args in (("Clima", "weather", {}), ("Agenda", "calendar_list", {"days": 1}),
                                  ("E-mails não lidos", "gmail_list", {"query": "is:unread", "max_results": 5})):
            if tool in reg.tools and reg.permission(reg.tools[tool]) != "deny":
                try:
                    r = await reg.call(tool, args, ctx)
                except Exception as e:  # noqa: BLE001
                    r = f"erro: {e}"
                parts.append(f"{label}: {r[:600]}")
        todo = todo_list()
        if todo != "Lista vazia.":
            parts.append("Tarefas:\n" + todo)
        return "\n".join(parts)
    R("daily_briefing", "resumo do dia: hora, clima, agenda, e-mails e tarefas", {}, daily_briefing, group="rotinas", owner_only=True)
