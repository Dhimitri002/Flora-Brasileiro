"""Mais habilidades (v1.3): finanças e dados do Brasil, utilidades de texto/dev, clima extra, rede e Windows."""
from __future__ import annotations

import base64
import colorsys
import datetime as dt
import hashlib
import json
import math
import os
import re
import secrets
import string
import subprocess
import threading
import time
from zoneinfo import ZoneInfo

import requests

from ..config import cfg, get_tz

IS_WIN = os.name == "nt"
NOWIN = 0x08000000 if IS_WIN else 0
UA = {"User-Agent": "Flora/1.3"}


def _get(url: str, **kw):
    r = requests.get(url, headers=UA, timeout=kw.pop("timeout", 12), **kw)
    r.raise_for_status()
    return r.json()


def _ps(cmd: str, timeout: int = 25) -> str:
    if not IS_WIN:
        return "Isso só funciona no Windows."
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", cmd], capture_output=True, text=True, timeout=timeout, creationflags=NOWIN)
    return (r.stdout or r.stderr or "").strip()


def _today() -> dt.date:
    return dt.datetime.now(get_tz()).date()


def _parse_date(s: str) -> dt.date:
    s = s.strip().lower()
    if s in ("hoje", "today"):
        return _today()
    if s in ("amanha", "amanhã"):
        return _today() + dt.timedelta(days=1)
    for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d/%m/%y", "%d-%m-%Y"):
        try:
            return dt.datetime.strptime(s, fmt).date()
        except ValueError:
            pass
    m = re.match(r"^(\d{1,2})/(\d{1,2})$", s)      # dd/mm = próxima ocorrência
    if m:
        d, mo = int(m.group(1)), int(m.group(2))
        y = _today().year
        c = dt.date(y, mo, d)
        return c if c >= _today() else dt.date(y + 1, mo, d)
    raise ValueError(f"Não entendi a data '{s}'. Use dd/mm/aaaa.")


# ------------------------------------------------------------------ dinheiro e Brasil
def currency_convert(amount: float, from_cur: str, to_cur: str = "BRL") -> str:
    a, f, t = float(str(amount).replace(",", ".")), from_cur.upper(), to_cur.upper()
    d = _get("https://api.frankfurter.app/latest", params={"amount": a, "from": f, "to": t})
    return f"{a:g} {f} = {d['rates'][t]:,.2f} {t} (cotação de {d['date']})".replace(",", "X").replace(".", ",").replace("X", ".")


def cep_lookup(cep: str) -> str:
    c = re.sub(r"\D", "", cep)
    d = _get(f"https://viacep.com.br/ws/{c}/json/")
    return "CEP não encontrado." if d.get("erro") else f"{d['logradouro']}, {d['bairro']} — {d['localidade']}/{d['uf']}"


def cnpj_lookup(cnpj: str) -> str:
    c = re.sub(r"\D", "", cnpj)
    d = _get(f"https://brasilapi.com.br/api/cnpj/v1/{c}")
    return f"{d.get('razao_social')} — {d.get('descricao_situacao_cadastral')}, {d.get('municipio')}/{d.get('uf')}. Atividade: {d.get('cnae_fiscal_descricao')}"


def holidays_br(year: int = 0) -> str:
    y = int(year or _today().year)
    d = _get(f"https://brasilapi.com.br/api/feriados/v1/{y}")
    today = _today().isoformat()
    nxt = [h for h in d if h["date"] >= today][:6] or d[:6]
    return "Próximos feriados: " + "; ".join(f"{h['date'][8:]}/{h['date'][5:7]} {h['name']}" for h in nxt)


def split_bill(total: float, people: int, tip_percent: float = 10) -> str:
    t, n, p = float(str(total).replace(",", ".")), max(1, int(people)), float(tip_percent)
    full = t * (1 + p / 100)
    return f"Conta R$ {t:.2f} + {p:g}% = R$ {full:.2f}. Para {n} pessoa(s): R$ {full / n:.2f} cada."


def loan_calc(amount: float, monthly_rate_percent: float, months: int) -> str:
    pv, i, n = float(amount), float(monthly_rate_percent) / 100, int(months)
    pmt = pv / n if i == 0 else pv * i / (1 - (1 + i) ** -n)
    return f"Parcela (Tabela Price): R$ {pmt:.2f} x {n} = R$ {pmt * n:.2f} (juros totais R$ {pmt * n - pv:.2f})."


def bmi_calc(weight_kg: float, height_m: float) -> str:
    w, h = float(weight_kg), float(height_m)
    h = h / 100 if h > 3 else h
    b = w / (h * h)
    cat = "abaixo do peso" if b < 18.5 else "peso normal" if b < 25 else "sobrepeso" if b < 30 else "obesidade"
    return f"IMC {b:.1f} ({cat}). É só uma referência; converse com um profissional de saúde para avaliações."


# ------------------------------------------------------------------ datas
def date_calc(start: str = "hoje", days: int = 0, end: str = "") -> str:
    a = _parse_date(start)
    if end:
        b = _parse_date(end)
        return f"De {a:%d/%m/%Y} até {b:%d/%m/%Y} são {(b - a).days} dias."
    r = a + dt.timedelta(days=int(days))
    return f"{a:%d/%m/%Y} {'+' if int(days) >= 0 else '-'} {abs(int(days))} dias = {r:%d/%m/%Y} ({['segunda', 'terça', 'quarta', 'quinta', 'sexta', 'sábado', 'domingo'][r.weekday()]})."


def countdown(date: str, label: str = "") -> str:
    d = _parse_date(date)
    n = (d - _today()).days
    what = label or d.strftime("%d/%m/%Y")
    return f"Faltam {n} dia(s) para {what}." if n > 0 else "É hoje!" if n == 0 else f"{what} foi há {-n} dia(s)."


def moon_phase() -> str:
    days = (dt.datetime.now(dt.timezone.utc) - dt.datetime(2000, 1, 6, 18, 14, tzinfo=dt.timezone.utc)).total_seconds() / 86400 % 29.530588853
    names = [(1.85, "lua nova 🌑"), (5.53, "crescente 🌒"), (9.22, "quarto crescente 🌓"), (12.91, "gibosa crescente 🌔"), (16.61, "lua cheia 🌕"),
             (20.30, "gibosa minguante 🌖"), (23.99, "quarto minguante 🌗"), (27.68, "minguante 🌘"), (30, "lua nova 🌑")]
    return "Fase da lua: " + next(n for lim, n in names if days < lim) + f" (dia {days:.0f} do ciclo)."


# ------------------------------------------------------------------ clima/ambiente
def _geo(place: str):
    g = _get("https://geocoding-api.open-meteo.com/v1/search", params={"name": place, "count": 1, "language": "pt"})
    if not g.get("results"):
        raise ValueError("Não achei esse lugar.")
    return g["results"][0]


def sun_times(place: str = "") -> str:
    p = _geo(place or cfg.get("location.city") or "Salvador")
    d = _get("https://api.open-meteo.com/v1/forecast", params={"latitude": p["latitude"], "longitude": p["longitude"], "daily": "sunrise,sunset,uv_index_max", "timezone": "auto", "forecast_days": 1})["daily"]
    return f"{p['name']}: nascer do sol {d['sunrise'][0][11:]}, pôr do sol {d['sunset'][0][11:]}, UV máximo {d['uv_index_max'][0]}."


def air_quality(place: str = "") -> str:
    p = _geo(place or cfg.get("location.city") or "Salvador")
    c = _get("https://air-quality-api.open-meteo.com/v1/air-quality", params={"latitude": p["latitude"], "longitude": p["longitude"], "current": "us_aqi,pm2_5,pm10"})["current"]
    aqi = c["us_aqi"]
    lvl = "boa" if aqi <= 50 else "moderada" if aqi <= 100 else "ruim para sensíveis" if aqi <= 150 else "ruim" if aqi <= 200 else "muito ruim"
    return f"Qualidade do ar em {p['name']}: {lvl} (AQI {aqi}, PM2.5 {c['pm2_5']}, PM10 {c['pm10']})."


# ------------------------------------------------------------------ texto e desenvolvimento
def password_generate(length: int = 16, symbols: bool = True) -> str:
    n = max(8, min(64, int(length)))
    alpha = string.ascii_letters + string.digits + ("!@#$%&*?-_" if symbols else "")
    while True:
        pw = "".join(secrets.choice(alpha) for _ in range(n))
        if any(c.islower() for c in pw) and any(c.isupper() for c in pw) and any(c.isdigit() for c in pw):
            return f"Senha gerada: {pw}  (não fica salva em lugar nenhum)"


def hash_text(text: str, algo: str = "sha256") -> str:
    a = algo.lower()
    if a not in ("md5", "sha1", "sha256", "sha512"):
        return "Algoritmos: md5, sha1, sha256, sha512."
    return f"{a}: {hashlib.new(a, text.encode()).hexdigest()}"


def b64_decode_loose(text: str) -> bytes:
    """Decodifica base64 mesmo com prefixo data:, quebras de linha, espaços, sem padding ou no formato urlsafe."""
    t = text.strip()
    if t.startswith("data:") and "," in t:
        t = t.split(",", 1)[1]
    t = "".join(t.split()).replace("-", "+").replace("_", "/")
    t += "=" * (-len(t) % 4)
    return base64.b64decode(t)


def base64_tool(text: str, mode: str = "encode") -> str:
    try:
        if str(mode).lower().startswith("enc"):
            return base64.b64encode(text.encode()).decode()
        return b64_decode_loose(text).decode("utf-8", "replace")
    except Exception as e:  # noqa: BLE001
        return f"Base64 inválido: {e}"


def text_stats(text: str) -> str:
    words = re.findall(r"\w+", text)
    return f"{len(text)} caracteres, {len(words)} palavras, {len(re.findall(r'[.!?]+', text)) or 1} frases, leitura ~{max(1, round(len(words) / 200))} min."


def json_format(text: str) -> str:
    try:
        return json.dumps(json.loads(text), indent=2, ensure_ascii=False)[:3000]
    except ValueError as e:
        return f"JSON inválido: {e}"


def regex_test(pattern: str, text: str) -> str:
    try:
        m = [x.group(0) for x in re.finditer(pattern, text)][:20]
    except re.error as e:
        return f"Regex inválida: {e}"
    return f"{len(m)} resultado(s): {m}" if m else "Nenhuma correspondência."


def color_info(color: str) -> str:
    c = color.strip().lstrip("#")
    if not re.fullmatch(r"[0-9a-fA-F]{6}", c):
        return "Use uma cor hexadecimal, ex. #ff8800."
    r, g, b = (int(c[i:i + 2], 16) for i in (0, 2, 4))
    h, l, s = colorsys.rgb_to_hls(r / 255, g / 255, b / 255)
    return f"#{c.lower()} = rgb({r}, {g}, {b}) = hsl({h * 360:.0f}°, {s * 100:.0f}%, {l * 100:.0f}%)"


def github_repo(repo: str) -> str:
    d = _get(f"https://api.github.com/repos/{repo.strip('/ ')}")
    return f"{d['full_name']}: {d.get('description') or 'sem descrição'} — ⭐ {d['stargazers_count']}, forks {d['forks_count']}, linguagem {d.get('language')}, atualizado {d['pushed_at'][:10]}."


def pypi_info(package: str) -> str:
    d = _get(f"https://pypi.org/pypi/{package.strip()}/json")["info"]
    return f"{d['name']} {d['version']}: {d.get('summary')} (instalar: pip install {d['name']})"


# ------------------------------------------------------------------ rede / pc
def ip_info() -> str:
    d = _get("https://ipinfo.io/json")
    return f"IP público {d.get('ip')} — {d.get('city')}/{d.get('region')}, {d.get('country')} ({d.get('org')})."


def speedtest_lite() -> str:
    t0 = time.time()
    r = requests.get("https://speed.cloudflare.com/__down", params={"bytes": 12_000_000}, timeout=40, stream=True)
    n = sum(len(c) for c in r.iter_content(262144))
    dt_ = max(0.01, time.time() - t0)
    return f"Download ~{n * 8 / dt_ / 1e6:.0f} Mbps (teste rápido de {n / 1e6:.0f} MB em {dt_:.1f}s)."


def youtube_search(query: str, limit: int = 5) -> str:
    try:
        import yt_dlp
    except ImportError:
        return "Falta a biblioteca 'yt-dlp' (pip install yt-dlp)."
    with yt_dlp.YoutubeDL({"quiet": True, "extract_flat": True, "skip_download": True}) as y:
        info = y.extract_info(f"ytsearch{max(1, min(10, int(limit)))}:{query}", download=False)
    return "\n".join(f"{e['title']} — https://www.youtube.com/watch?v={e['id']}" for e in info.get("entries", [])) or "Nada encontrado."


def top_processes(limit: int = 6) -> str:
    try:
        import psutil
    except ImportError:
        return "Falta 'psutil' (pip install psutil)."
    for p in psutil.process_iter():
        try:
            p.cpu_percent(None)
        except Exception:  # noqa: BLE001
            pass
    time.sleep(0.6)
    rows = []
    for p in psutil.process_iter(["name", "memory_info"]):
        try:
            rows.append((p.cpu_percent(None), p.info["name"], p.info["memory_info"].rss / 1e6))
        except Exception:  # noqa: BLE001
            pass
    rows.sort(reverse=True)
    mem = sorted(rows, key=lambda r: -r[2])[:3]
    return "CPU: " + ", ".join(f"{n} {c:.0f}%" for c, n, _ in rows[: int(limit)]) + " | Memória: " + ", ".join(f"{n} {m:.0f}MB" for _, n, m in mem)


def wifi_info() -> str:
    if not IS_WIN:
        return "Só no Windows."
    out = _ps("netsh wlan show interfaces")
    keep = [ln.strip() for ln in out.splitlines() if re.match(r"\s*(SSID|Sinal|Signal|Velocidade|Receive rate|Taxa de recep|Canal|Channel)", ln)]
    return "\n".join(keep) or "Sem Wi-Fi conectado (ou cabo)."


def minimize_all() -> str:
    return _ps("(New-Object -ComObject Shell.Application).MinimizeAll()") or "Minimizei tudo."


def empty_recycle_bin() -> str:
    return _ps("Clear-RecycleBin -Force -ErrorAction SilentlyContinue") or "Lixeira esvaziada."


def dark_mode(on: bool = True) -> str:
    v = 0 if str(on).lower() in ("true", "1", "sim", "on") else 1
    return _ps(f"$p='HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Themes\\Personalize'; Set-ItemProperty $p AppsUseLightTheme {v}; Set-ItemProperty $p SystemUsesLightTheme {v}") or f"Tema {'escuro' if v == 0 else 'claro'} ativado."


def pomodoro(app, work_min: float = 25, rest_min: float = 5, cycles: int = 4) -> str:
    cycles = max(1, min(8, int(cycles)))

    def say(t: str) -> None:
        app.bus.emit("toast", level="info", text=t)
        app.bus.emit("message", role="assistant", text=t, source="reminder", conv="main")
        if app.loop:
            import asyncio
            asyncio.run_coroutine_threadsafe(app.speak(t), app.loop)

    def run() -> None:
        for i in range(cycles):
            time.sleep(float(work_min) * 60)
            say(f"Foco {i + 1}/{cycles} concluído! Hora de descansar {rest_min:g} minutos.")
            time.sleep(float(rest_min) * 60)
            say("Descanso acabou. Bora voltar!" if i + 1 < cycles else "Pomodoro completo! Ótimo trabalho!")
    threading.Thread(target=run, daemon=True).start()
    return f"Pomodoro iniciado: {cycles} ciclos de {work_min:g} min de foco + {rest_min:g} de descanso."


def register(reg) -> None:
    app = reg.app

    def R(name, desc, params, fn, **kw):
        reg.register(name, desc, params, **kw)(fn)

    R("currency_convert", "converte valores entre moedas (dólar, euro, real...)", {"amount": "valor", "from_cur": "moeda de origem (USD, EUR...)", "to_cur": "moeda de destino (padrão BRL)"}, currency_convert, group="finanças")
    R("cep_lookup", "busca o endereço de um CEP", {"cep": "CEP"}, cep_lookup, group="brasil")
    R("cnpj_lookup", "consulta dados públicos de um CNPJ", {"cnpj": "CNPJ"}, cnpj_lookup, group="brasil")
    R("holidays_br", "próximos feriados nacionais do Brasil", {"year": "(opcional) ano"}, holidays_br, group="brasil")
    R("split_bill", "divide a conta com gorjeta", {"total": "valor", "people": "pessoas", "tip_percent": "(opcional) gorjeta %"}, split_bill, group="finanças")
    R("loan_calc", "simula parcela de financiamento (Tabela Price)", {"amount": "valor", "monthly_rate_percent": "juros ao mês em %", "months": "meses"}, loan_calc, group="finanças")
    R("bmi_calc", "calcula o IMC", {"weight_kg": "peso em kg", "height_m": "altura em metros"}, bmi_calc, group="utilidades")
    R("date_calc", "soma dias a uma data ou conta dias entre duas datas", {"start": "data inicial (hoje, dd/mm/aaaa)", "days": "dias a somar", "end": "(opcional) data final para contar dias"}, date_calc, group="utilidades")
    R("countdown", "quantos dias faltam para uma data", {"date": "dd/mm ou dd/mm/aaaa", "label": "(opcional) nome do evento"}, countdown, group="utilidades")
    R("moon_phase", "fase atual da lua", {}, moon_phase, group="utilidades")
    R("sun_times", "nascer e pôr do sol e índice UV", {"place": "(opcional) cidade"}, sun_times, group="clima")
    R("air_quality", "qualidade do ar de uma cidade", {"place": "(opcional) cidade"}, air_quality, group="clima")
    R("password_generate", "gera uma senha forte aleatória", {"length": "tamanho (16)", "symbols": "usar símbolos (true)"}, password_generate, group="dev", owner_only=True)
    R("hash_text", "calcula hash (md5, sha1, sha256, sha512) de um texto", {"text": "texto", "algo": "algoritmo"}, hash_text, group="dev")
    R("base64_tool", "codifica ou decodifica base64", {"text": "texto", "mode": "encode ou decode"}, base64_tool, group="dev")
    R("text_stats", "conta caracteres, palavras e tempo de leitura", {"text": "texto"}, text_stats, group="dev")
    R("json_format", "formata e valida JSON", {"text": "json"}, json_format, group="dev")
    R("regex_test", "testa uma expressão regular num texto", {"pattern": "regex", "text": "texto"}, regex_test, group="dev")
    R("color_info", "converte cor hexadecimal em RGB e HSL", {"color": "#rrggbb"}, color_info, group="dev")
    R("github_repo", "informações de um repositório público do GitHub", {"repo": "dono/nome"}, github_repo, group="dev")
    R("pypi_info", "versão e resumo de um pacote Python no PyPI", {"package": "nome"}, pypi_info, group="dev")
    R("ip_info", "seu IP público e localização aproximada", {}, ip_info, group="rede", owner_only=True)
    R("speedtest_lite", "teste rápido de velocidade de download", {}, speedtest_lite, group="rede", owner_only=True)
    R("youtube_search", "procura vídeos no YouTube e devolve os links", {"query": "busca", "limit": "quantidade"}, youtube_search, group="web")
    R("top_processes", "programas que mais usam CPU e memória agora", {"limit": "quantidade"}, top_processes, group="pc", owner_only=True)
    R("wifi_info", "sinal e velocidade do Wi-Fi", {}, wifi_info, group="rede", owner_only=True)
    R("minimize_all", "minimiza todas as janelas (mostrar a área de trabalho)", {}, minimize_all, group="pc", owner_only=True)
    R("empty_recycle_bin", "esvazia a lixeira do Windows", {}, empty_recycle_bin, group="pc", owner_only=True, risk="ask")
    R("dark_mode", "liga/desliga o tema escuro do Windows", {"on": "true para escuro, false para claro"}, dark_mode, group="pc", owner_only=True)
    R("pomodoro", "inicia ciclos de foco e descanso (pomodoro) que ela avisa falando", {"work_min": "minutos de foco", "rest_min": "minutos de descanso", "cycles": "ciclos"}, lambda work_min=25, rest_min=5, cycles=4: pomodoro(app, work_min, rest_min, cycles), group="geral", owner_only=True)
