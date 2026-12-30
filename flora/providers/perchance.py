"""Gerador de imagens do Perchance (grátis, sem cadastro) através de um navegador invisível (Playwright).

A página do Perchance carrega o gerador dentro de iframes, então o código procura, em TODOS os frames,
a caixa de descrição e o botão de gerar, clica, e depois recolhe as imagens novas que aparecerem
(blob:, data: ou http). Se não conseguir ler os bytes, tira um print do elemento da imagem.
Pode gerar N imagens: clica em gerar N vezes e junta tudo que for novo.

Atenção: o site muda sem aviso. Se o Perchance falhar, a Flora cai automaticamente para Pollinations/HF
(veja providers/image.py). Os seletores ficam em SELECTORS para ajuste rápido.
"""
from __future__ import annotations

import base64
import hashlib
import re
import subprocess
import sys
import time

from ..config import DATA, cfg

URL = "https://perchance.org/ai-text-to-image-generator"
PROFILE = DATA / "browser_profile"

SELECTORS = {
    "prompt": ["textarea[placeholder*='escri' i]", "textarea[placeholder*='descri' i]", "textarea[placeholder*='prompt' i]",
               "textarea[placeholder*='describe' i]", "textarea"],
    "button": ["button:has-text('generate')", "button:has-text('gerar')", "button:has-text('Generate')",
               "#generateButtonEl", "button[type=submit]"],
}

_JS_IMAGES = """
() => {
  const out = [];
  const els = [...document.querySelectorAll('img, canvas')];
  els.forEach((el, i) => {
    const w = el.naturalWidth || el.width || 0, h = el.naturalHeight || el.height || 0;
    if (w < 220 || h < 220) return;
    const r = el.getBoundingClientRect();
    if (r.width < 80 || r.height < 80) return;
    el.setAttribute('data-flora-i', String(i));
    out.push({i, tag: el.tagName, src: (el.currentSrc || el.src || '').slice(0, 300), w, h});
  });
  return out;
}
"""

_JS_READ = """
async (i) => {
  const el = document.querySelector('[data-flora-i="' + i + '"]');
  if (!el) return null;
  try {
    if (el.tagName === 'CANVAS') return el.toDataURL('image/png');
    const src = el.currentSrc || el.src;
    if (src.startsWith('data:')) return src;
    const b = await (await fetch(src)).blob();
    return await new Promise(res => { const f = new FileReader(); f.onload = () => res(f.result); f.readAsDataURL(b); });
  } catch (e) { return null; }
}
"""


class PerchanceError(RuntimeError):
    pass


def _ensure_browser(log) -> None:
    log("Instalando o Chromium da Flora (1ª vez, ~150 MB)…")
    subprocess.run([sys.executable, "-m", "playwright", "install", "chromium"], check=False,
                   creationflags=0x08000000 if sys.platform == "win32" else 0, timeout=900)


def _first(frame, selectors: list[str]):
    for sel in selectors:
        try:
            loc = frame.locator(sel)
            n = loc.count()
            for k in range(n):
                el = loc.nth(k)
                if el.is_visible():
                    return el
        except Exception:  # noqa: BLE001
            continue
    return None


def _find_ui(page, secs: int = 60):
    end = time.time() + secs
    while time.time() < end:
        for fr in page.frames:
            box = _first(fr, SELECTORS["prompt"])
            if box:
                btn = _first(fr, SELECTORS["button"])
                if btn:
                    return fr, box, btn
        page.wait_for_timeout(700)
    raise PerchanceError("não achei a caixa de descrição/botão do Perchance (o site pode ter mudado)")


def _collect(page, seen: set[str]) -> list[tuple[str, bytes]]:
    found = []
    for fr in page.frames:
        try:
            items = fr.evaluate(_JS_IMAGES)
        except Exception:  # noqa: BLE001
            continue
        for it in items:
            data = None
            try:
                url = fr.evaluate(_JS_READ, it["i"])
                if url and "," in url:
                    data = base64.b64decode(("".join(url.split(",", 1)[1].split())) + "=" * (-len("".join(url.split(",", 1)[1].split())) % 4))
            except Exception:  # noqa: BLE001
                data = None
            if not data:
                try:
                    data = fr.locator(f'[data-flora-i="{it["i"]}"]').first.screenshot(type="png")
                except Exception:  # noqa: BLE001
                    continue
            h = hashlib.sha1(data).hexdigest()
            if h in seen or len(data) < 8000:
                continue
            seen.add(h)
            found.append((h, data))
    return found


def generate(prompt: str, n: int = 1, log=lambda s: None, per_image_timeout: int = 150) -> list[bytes]:
    """Devolve até n imagens (bytes PNG/JPEG). Levanta PerchanceError se não conseguir nenhuma."""
    from playwright.sync_api import Error as PWError
    from playwright.sync_api import sync_playwright
    n = max(1, min(int(n), 12))
    out: list[bytes] = []
    PROFILE.mkdir(exist_ok=True)
    for attempt in range(2):
        try:
            with sync_playwright() as pw:
                ctx = pw.chromium.launch_persistent_context(
                    str(PROFILE), headless=True, viewport={"width": 1280, "height": 1000},
                    args=["--disable-blink-features=AutomationControlled"], locale="en-US")
                try:
                    page = ctx.pages[0] if ctx.pages else ctx.new_page()
                    page.goto(URL, wait_until="domcontentloaded", timeout=60000)
                    seen: set[str] = set()
                    fr, box, btn = _find_ui(page)
                    # imagens que já estavam na página (exemplos) entram como "vistas"
                    _collect(page, seen)
                    box.click()
                    box.fill(prompt[:1500])
                    for k in range(n):
                        if k:
                            page.wait_for_timeout(600)
                        before = len(out)
                        try:
                            btn.click(timeout=8000)
                        except PWError:
                            fr, box, btn = _find_ui(page, 15)
                            btn.click(timeout=8000)
                        end = time.time() + per_image_timeout
                        quiet_since = None
                        while time.time() < end:
                            page.wait_for_timeout(1500)
                            new = _collect(page, seen)
                            for _, data in new:
                                out.append(data)
                            if len(out) > before:
                                # espera mais um pouco: o gerador pode devolver várias imagens por clique
                                quiet_since = quiet_since or time.time()
                                if time.time() - quiet_since > 6 or len(out) >= n:
                                    break
                        if len(out) >= n:
                            break
                        log(f"Perchance: {len(out)}/{n} imagens")
                finally:
                    ctx.close()
            break
        except PWError as e:
            if attempt == 0 and re.search(r"Executable doesn't exist|playwright install", str(e)):
                _ensure_browser(log)
                continue
            raise PerchanceError(str(e)[:200])
    if not out:
        raise PerchanceError("o Perchance não devolveu imagens")
    return out[:max(n, 1) if cfg.get("image.strict_count", False) else len(out)]
