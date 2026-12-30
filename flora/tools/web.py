"""Pesquisa na web: DuckDuckGo, Wikipedia, leitura de páginas e navegador oculto (Playwright)."""
from __future__ import annotations

import re
import urllib.parse

import requests

UA = {"User-Agent": "Flora/1.0 (assistente pessoal; contato local)"}


def web_search(query: str, max_results: int = 5) -> str:
    from ddgs import DDGS
    with DDGS() as d:
        res = list(d.text(query, region="br-pt", max_results=int(max_results)))
    if not res:
        return "Nada encontrado."
    return "\n".join(f"- {r.get('title', '')}: {(r.get('body') or '')[:220]} ({r.get('href', '')})" for r in res)


def news_search(query: str, max_results: int = 5) -> str:
    from ddgs import DDGS
    with DDGS() as d:
        res = list(d.news(query, region="br-pt", max_results=int(max_results)))
    return "\n".join(f"- {r.get('title', '')} ({r.get('source', '')}, {r.get('date', '')[:10]}): {(r.get('body') or '')[:160]}" for r in res) or "Nada encontrado."


def wikipedia(topic: str, lang: str = "pt") -> str:
    base = f"https://{lang}.wikipedia.org"
    s = requests.get(f"{base}/w/api.php", headers=UA, timeout=15,
                     params={"action": "opensearch", "search": topic, "limit": 1, "format": "json"}).json()
    if not s[1]:
        return f"Não achei '{topic}' na Wikipedia ({lang})."
    title = s[1][0]
    r = requests.get(f"{base}/api/rest_v1/page/summary/{urllib.parse.quote(title)}", headers=UA, timeout=15)
    j = r.json()
    return f"{j.get('title')}: {j.get('extract', '')[:1800]}\nFonte: {j.get('content_urls', {}).get('desktop', {}).get('page', '')}"


def fetch_page(url: str) -> str:
    r = requests.get(url, headers=UA, timeout=20)
    html = r.text
    try:
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(html, "html.parser")
        for t in soup(["script", "style", "nav", "footer", "header", "noscript"]):
            t.decompose()
        text = soup.get_text(" ", strip=True)
    except ImportError:
        text = re.sub(r"<[^>]+>", " ", html)
    return re.sub(r"\s+", " ", text)[:4500]


def browse_hidden(url: str, selector: str = "") -> str:
    """Abre a página num navegador invisível (Chromium headless) e devolve o texto, útil para sites com JavaScript."""
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(headless=True)
        try:
            page = b.new_page()
            page.goto(url, timeout=30000, wait_until="domcontentloaded")
            page.wait_for_timeout(1500)
            text = page.inner_text(selector or "body")
        finally:
            b.close()
    return re.sub(r"\s+", " ", text)[:4500]


def register(reg) -> None:
    g = "web"
    reg.register("web_search", "pesquisa na internet (DuckDuckGo)", {"query": "busca"}, group=g)(web_search)
    reg.register("news_search", "últimas notícias sobre um assunto", {"query": "assunto"}, group=g)(news_search)
    reg.register("wikipedia", "resumo de um tema na Wikipedia", {"topic": "tema", "lang": "pt ou en"}, group=g)(wikipedia)
    reg.register("fetch_page", "lê o texto de uma página web", {"url": "endereço"}, group=g)(fetch_page)
    reg.register("browse_hidden", "abre um site num navegador oculto (JS) e lê o texto", {"url": "endereço", "selector": "(opcional) seletor CSS"}, group=g, owner_only=True)(browse_hidden)
