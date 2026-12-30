"""Acesso à internet para o bot: gifs (Tenor/Giphy/nekos.best), imagens de bichinhos, memes e APIs gratuitas."""
from __future__ import annotations

import random

import aiohttp

from ..config import get_keys

UA = {"User-Agent": "FloraBot/1.3 (+https://github.com)"}

# GIFs de reação sem chave nenhuma (nekos.best): ação -> rótulo de verbo
REACTIONS = {
    "hug": "abraçou", "kiss": "beijou", "pat": "fez carinho em", "slap": "deu um tapa em", "cuddle": "aconchegou", "poke": "cutucou",
    "bite": "mordeu", "punch": "socou", "wave": "acenou para", "highfive": "bateu na mão de", "feed": "deu comida para",
    "tickle": "fez cócegas em", "kick": "chutou", "shoot": "atirou em", "handhold": "deu a mão para", "wink": "piscou para",
    "cry": "está chorando", "laugh": "está rindo", "dance": "está dançando", "blush": "ficou vermelho(a)", "smile": "está sorrindo",
    "pout": "está emburrado(a)", "sleep": "foi dormir", "think": "está pensando", "shrug": "deu de ombros", "bored": "está entediado(a)",
    "happy": "está feliz", "facepalm": "fez facepalm", "yeet": "arremessou", "nom": "está comendo", "stare": "encarou", "baka": "chamou de baka",
    "smug": "está convencido(a)", "thumbsup": "deu joinha", "nod": "concordou", "nope": "negou",
}


async def _get_json(url: str, params: dict | None = None, timeout: int = 12):
    async with aiohttp.ClientSession(headers=UA, timeout=aiohttp.ClientTimeout(total=timeout)) as s:
        async with s.get(url, params=params) as r:
            if r.status >= 400:
                raise RuntimeError(f"HTTP {r.status}")
            return await r.json(content_type=None)


async def get_json(url: str, params: dict | None = None):
    return await _get_json(url, params)


async def get_text(url: str, params: dict | None = None, timeout: int = 12) -> str:
    async with aiohttp.ClientSession(headers=UA, timeout=aiohttp.ClientTimeout(total=timeout)) as s:
        async with s.get(url, params=params) as r:
            r.raise_for_status()
            return await r.text()


async def reaction_gif(kind: str) -> tuple[str, str]:
    """(url, nome do anime) de um gif de reação."""
    d = await _get_json(f"https://nekos.best/api/v2/{kind}")
    r = d["results"][0]
    return r["url"], r.get("anime_name", "")


async def search_gif(query: str, limit: int = 12) -> str | None:
    """Procura um gif: Tenor (chave própria) → Giphy (chave própria) → Tenor/Giphy com chaves públicas de demonstração."""
    tenor = (get_keys(["TENOR_API_KEY"]) or [""])[0]
    giphy = (get_keys(["GIPHY_API_KEY"]) or [""])[0]
    tries = []
    if tenor:
        tries.append(("tenor2", tenor))
    if giphy:
        tries.append(("giphy", giphy))
    tries += [("tenor1", "LIVDSRZULELA"), ("giphy", "dc6zaTOxFJmzC")]       # chaves públicas de demonstração (podem falhar)
    for kind, key in tries:
        try:
            if kind == "tenor2":
                d = await _get_json("https://tenor.googleapis.com/v2/search", {"q": query, "key": key, "limit": limit, "locale": "pt_BR", "contentfilter": "medium", "media_filter": "gif"})
                res = d.get("results", [])
                if res:
                    return random.choice(res)["media_formats"]["gif"]["url"]
            elif kind == "tenor1":
                d = await _get_json("https://api.tenor.com/v1/search", {"q": query, "key": key, "limit": limit, "locale": "pt_BR", "contentfilter": "medium"})
                res = d.get("results", [])
                if res:
                    return random.choice(res)["media"][0]["gif"]["url"]
            else:
                d = await _get_json("https://api.giphy.com/v1/gifs/search", {"q": query, "api_key": key, "limit": limit, "lang": "pt", "rating": "pg-13"})
                res = d.get("data", [])
                if res:
                    return random.choice(res)["images"]["original"]["url"]
        except Exception:  # noqa: BLE001
            continue
    return None


async def meme() -> tuple[str, str]:
    d = await _get_json("https://meme-api.com/gimme/memesbr")
    return d["url"], d.get("title", "")


async def animal(kind: str) -> str:
    if kind == "gato":
        return (await _get_json("https://api.thecatapi.com/v1/images/search"))[0]["url"]
    if kind == "cachorro":
        return (await _get_json("https://dog.ceo/api/breeds/image/random"))["message"]
    if kind == "raposa":
        return (await _get_json("https://randomfox.ca/floof/"))["image"]
    if kind == "pato":
        return (await _get_json("https://random-d.uk/api/v2/random"))["url"]
    raise ValueError(kind)


async def anime_search(q: str) -> dict | None:
    d = await _get_json("https://api.jikan.moe/v4/anime", {"q": q, "limit": 1, "sfw": "true"})
    return (d.get("data") or [None])[0]


async def random_character() -> dict:
    """Personagem aleatório do MyAnimeList (Jikan, sem chave)."""
    d = (await _get_json("https://api.jikan.moe/v4/random/characters"))["data"]
    series = ""
    try:
        a = (await _get_json(f"https://api.jikan.moe/v4/characters/{d['mal_id']}/anime")).get("data") or []
        if a:
            series = a[0]["anime"]["title"]
        else:
            m = (await _get_json(f"https://api.jikan.moe/v4/characters/{d['mal_id']}/manga")).get("data") or []
            series = m[0]["manga"]["title"] if m else ""
    except Exception:  # noqa: BLE001
        pass
    img = (d.get("images", {}).get("jpg", {}) or {}).get("image_url") or ""
    return {"cid": d["mal_id"], "name": d["name"], "series": series or "?", "image": img, "favorites": d.get("favorites", 0)}


async def weather(city: str) -> str:
    g = await _get_json("https://geocoding-api.open-meteo.com/v1/search", {"name": city, "count": 1, "language": "pt"})
    if not g.get("results"):
        return "Não achei essa cidade."
    p = g["results"][0]
    w = await _get_json("https://api.open-meteo.com/v1/forecast", {"latitude": p["latitude"], "longitude": p["longitude"], "timezone": "auto",
                        "current": "temperature_2m,apparent_temperature,relative_humidity_2m,weather_code,wind_speed_10m",
                        "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max", "forecast_days": 3})
    c, d = w["current"], w["daily"]
    cod = {0: "céu limpo", 1: "quase limpo", 2: "parcialmente nublado", 3: "nublado", 45: "neblina", 48: "neblina", 51: "garoa", 53: "garoa", 55: "garoa forte",
           61: "chuva fraca", 63: "chuva", 65: "chuva forte", 80: "pancadas de chuva", 81: "pancadas de chuva", 82: "temporal", 95: "trovoada", 96: "trovoada com granizo", 99: "trovoada com granizo"}.get(c["weather_code"], "tempo variável")
    nome = f"{p['name']}, {p.get('admin1', '')}".strip(", ")
    lines = [f"**{nome}**: {c['temperature_2m']}°C (sensação {c['apparent_temperature']}°C), {cod}, umidade {c['relative_humidity_2m']}%, vento {c['wind_speed_10m']} km/h"]
    for i, day in enumerate(d["time"]):
        lines.append(f"{day[5:]}: {d['temperature_2m_min'][i]}° a {d['temperature_2m_max'][i]}°, chuva {d['precipitation_probability_max'][i]}%")
    return "\n".join(lines)


async def rates(base: str = "USD") -> str:
    pairs = {"USD": "USD-BRL", "EUR": "EUR-BRL", "BTC": "BTC-BRL", "GBP": "GBP-BRL", "ARS": "ARS-BRL", "JPY": "JPY-BRL"}
    key = pairs.get(base.upper())
    if not key:
        return "Moedas: " + ", ".join(pairs)
    d = await _get_json(f"https://economia.awesomeapi.com.br/json/last/{key}")
    v = list(d.values())[0]
    return f"1 {base.upper()} = R$ {float(v['bid']):.2f} (variação {v['pctChange']}%)"


async def cep(code: str) -> str:
    code = "".join(ch for ch in code if ch.isdigit())
    d = await _get_json(f"https://viacep.com.br/ws/{code}/json/")
    if d.get("erro"):
        return "CEP não encontrado."
    return f"{d['logradouro']}, {d['bairro']}, {d['localidade']}-{d['uf']}"
