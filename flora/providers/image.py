"""Geração de imagens: você escolhe o motor (ou 'auto' tenta em ordem).

Motores:
  perchance    grátis, sem chave, usa o navegador interno (abre o site e clica em gerar)
  pollinations grátis sem chave (limite de ritmo no modo anônimo); chave opcional POLLINATIONS_KEY
  horde        AI Horde: comunitário, grátis, sem conta (chave anônima) — fila pode demorar; aceita modo sem filtro
  together     FLUX.1-schnell grátis na Together (chave TOGETHER_API_KEY)
  cloudflare   Stable Diffusion XL no Workers AI (CF_ACCOUNT_ID + CF_API_TOKEN, plano grátis)
  huggingface  FLUX.1-schnell (HF_TOKEN grátis)
  local        Stable Diffusion no seu PC (Automatic1111/Forge/SD.Next com --api): sem limite, sem filtro, sua GPU
Cada serviço tem as próprias regras de conteúdo; a Flora só repassa o seu pedido.
"""
from __future__ import annotations

import base64
import random
import re
import time
import urllib.parse

import requests

from ..config import DATA, cfg, get_keys

IMG_DIR = DATA / "images"
IMG_DIR.mkdir(exist_ok=True)

# trava fixa, independente do motor: nada sexual envolvendo menores
_MINOR = re.compile(r"\b(crian[cç]a|menor de idade|crian[cç]as|child|kid|minor|loli|shota|infantil|menina de \d|menino de \d|teen\s?girl|underage)\b", re.I)
_SEXUAL = re.compile(r"\b(nu[ad]?s?|nude|naked|sexo|sex|porn|nsfw|er[oó]tic|explicit|expl[ií]cit|topless|seios|bunda)\w*", re.I)

INFO = {
    "perchance": ("Perchance", "grátis, sem chave, navegador interno", []),
    "pollinations": ("Pollinations", "grátis, sem chave (anônimo tem limite de ritmo)", []),
    "horde": ("AI Horde", "grátis, comunitário, fila; aceita modo sem filtro", []),
    "together": ("Together FLUX", "grátis com chave", ["TOGETHER_API_KEY"]),
    "cloudflare": ("Cloudflare SDXL", "grátis com conta Cloudflare", ["CF_ACCOUNT_ID", "CF_API_TOKEN"]),
    "huggingface": ("Hugging Face FLUX", "grátis com token", ["HF_TOKEN"]),
    "local": ("Stable Diffusion no PC", "Automatic1111/Forge com --api (http://127.0.0.1:7860): sem limite e sem filtro", []),
}


def _need(names: list[str]) -> list[str]:
    return [k for k in names if not get_keys([k])]


_poll_last = [0.0]


def _pollinations(prompt: str, w: int, h: int) -> bytes:
    """Endpoint anônimo antigo (1 pedido a cada ~15 s). Com POLLINATIONS_KEY usa o endpoint novo, sem espera."""
    key = get_keys(["POLLINATIONS_KEY"])
    seed = random.randint(1, 10**6)
    if key:
        url = "https://gen.pollinations.ai/image/" + urllib.parse.quote(prompt[:900])
        headers = {"Authorization": f"Bearer {key[0]}"}
    else:
        url = "https://image.pollinations.ai/prompt/" + urllib.parse.quote(prompt[:900])
        headers = {}
        wait = 16 - (time.time() - _poll_last[0])
        if wait > 0:
            time.sleep(min(wait, 16))
    params = {"width": w, "height": h, "model": cfg.get("image.model", "flux"), "nologo": "true", "safe": "false", "seed": seed}
    r = None
    for attempt in range(3):
        _poll_last[0] = time.time()
        r = requests.get(url, params=params, headers=headers, timeout=120)
        if r.status_code == 429 and attempt < 2:
            time.sleep(17)
            continue
        if r.status_code >= 500 and attempt < 2 and not key:
            params["model"] = "turbo"
            time.sleep(3)
            continue
        break
    if r.status_code != 200 or not r.headers.get("content-type", "").startswith("image"):
        hint = " (crie uma chave grátis em enter.pollinations.ai e salve em POLLINATIONS_KEY)" if r.status_code in (401, 403, 429) else ""
        raise RuntimeError(f"HTTP {r.status_code}{hint}")
    return r.content


# ---------------------------------------------------------------- AI Horde (grátis, comunitário, aceita modo sem filtro)
HORDE = "https://aihorde.net/api/v2"
# preferências por estilo (nomes oficiais dos modelos da Horde). Só usa o que tem worker online agora.
HORDE_PREF = {
    "realista": ["Flux.1-Schnell fp8 (Compact)", "AlbedoBase XL (SDXL)", "Juggernaut XL", "ICBINP XL", "RealVisXL", "Realistic Vision", "Deliberate", "stable_diffusion"],
    "anime": ["WAI-NSFW-illustrious-SDXL", "Hassaku XL (Illustrious)", "Pony Diffusion XL", "Animagine XL", "Anything Diffusion", "Counterfeit", "Dreamshaper"],
    "geral": ["AlbedoBase XL (SDXL)", "Flux.1-Schnell fp8 (Compact)", "Juggernaut XL", "Dreamshaper", "Deliberate", "stable_diffusion"],
}
_horde_cache: dict = {"t": 0.0, "models": {}}


def horde_models(force: bool = False) -> dict[str, int]:
    """Modelos de imagem com worker online agora: {nome: nº de workers}."""
    if not force and time.time() - _horde_cache["t"] < 600 and _horde_cache["models"]:
        return _horde_cache["models"]
    r = requests.get(f"{HORDE}/status/models", params={"type": "image"}, headers={"Client-Agent": "Flora:1.6:loborgy"}, timeout=25)
    r.raise_for_status()
    m = {x["name"]: int(x.get("count", 0)) for x in r.json() if int(x.get("count", 0)) > 0}
    _horde_cache.update(t=time.time(), models=m)
    return m


def horde_pick(style: str = "geral", n: int = 3) -> list[str]:
    forced = cfg.get("image.horde_model", "auto")
    avail = horde_models()
    if forced and forced != "auto" and forced in avail:
        return [forced]
    prefs = HORDE_PREF.get(style, HORDE_PREF["geral"]) + HORDE_PREF["geral"]
    out = []
    for want in prefs:
        for name in avail:
            if name.lower() == want.lower() or (want.lower() in name.lower() and len(want) > 6):
                if name not in out:
                    out.append(name)
    if not out:                       # nada da lista: pega os mais disponíveis
        out = sorted(avail, key=avail.get, reverse=True)
    return out[:n]


def _horde(prompt: str, w: int, h: int) -> bytes:
    key = (get_keys(["HORDE_API_KEY"]) or ["0000000000"])[0]
    anon = key == "0000000000"
    w, h = (min(w, 640), min(h, 640)) if anon else (min(w, 1024), min(h, 1024))
    w, h = max(256, w - w % 64), max(256, h - h % 64)
    nsfw = bool(cfg.get("image.nsfw"))
    style = cfg.get("image.style", "geral")
    try:
        models = horde_pick(style)
    except Exception:  # noqa: BLE001
        models = []
    hd = {"apikey": key, "Client-Agent": "Flora:1.6:loborgy", "Content-Type": "application/json"}
    body = {"prompt": prompt[:900] + " ### blurry, lowres, bad anatomy, extra fingers, watermark, text", "nsfw": nsfw, "censor_nsfw": not nsfw,
            "r2": True, "slow_workers": True, "trusted_workers": False,
            "params": {"width": w, "height": h, "steps": 20 if anon else 28, "n": 1, "sampler_name": "k_euler_a", "cfg_scale": 6.5,
                       "karras": True, "post_processing": []}}
    if models:
        body["models"] = models
    r = requests.post(f"{HORDE}/generate/async", json=body, headers=hd, timeout=40)
    if r.status_code == 400 and "kudos" in r.text.lower() and (w > 512 or h > 512):
        body["params"].update(width=512, height=512, steps=16)       # anônimo sem kudos: reduz o pedido
        r = requests.post(f"{HORDE}/generate/async", json=body, headers=hd, timeout=40)
    if r.status_code not in (200, 202):
        msg = r.text[:160].replace("\n", " ")
        if r.status_code == 429:
            msg = "limite de pedidos simultâneos da Horde: espere um pouco"
        raise RuntimeError(f"horde {r.status_code}: {msg}")
    rid = r.json()["id"]
    end = time.time() + 300
    last_q = None
    while time.time() < end:
        time.sleep(4)
        s = requests.get(f"{HORDE}/generate/check/{rid}", headers=hd, timeout=30).json()
        if s.get("faulted"):
            raise RuntimeError("horde: falha no trabalho (nenhum worker aceitou)")
        if not s.get("is_possible", True):
            requests.delete(f"{HORDE}/generate/status/{rid}", headers=hd, timeout=10)
            raise RuntimeError("horde: nenhum worker online para esse pedido (tente sem modo sem filtro ou outro estilo)")
        last_q = s.get("queue_position")
        if s.get("done"):
            st = requests.get(f"{HORDE}/generate/status/{rid}", headers=hd, timeout=30).json()
            gens = st.get("generations") or []
            if not gens:
                raise RuntimeError("horde: terminou sem imagem")
            g = gens[0]
            if g.get("censored"):
                raise RuntimeError("horde: imagem barrada pelo filtro do worker (ative o modo sem filtro)")
            img = g["img"]
            if img.startswith("http"):
                return requests.get(img, timeout=60).content
            from ..tools.skills3 import b64_decode_loose
            return b64_decode_loose(img)
    try:
        requests.delete(f"{HORDE}/generate/status/{rid}", headers=hd, timeout=10)
    except requests.RequestException:
        pass
    raise RuntimeError(f"horde: fila demorou demais (posição {last_q}). Tente de novo ou use outro motor")


def _together(prompt: str, w: int, h: int) -> bytes:
    k = get_keys(["TOGETHER_API_KEY"])
    if not k:
        raise RuntimeError("sem TOGETHER_API_KEY")
    r = requests.post("https://api.together.xyz/v1/images/generations", headers={"Authorization": f"Bearer {k[0]}"},
                      json={"model": "black-forest-labs/FLUX.1-schnell-Free", "prompt": prompt[:900], "width": min(w, 1024), "height": min(h, 1024),
                            "steps": 4, "n": 1, "response_format": "b64_json"}, timeout=120)
    if r.status_code != 200:
        raise RuntimeError(f"together {r.status_code}: {r.text[:120]}")
    from ..tools.skills3 import b64_decode_loose
    return b64_decode_loose(r.json()["data"][0]["b64_json"])


def _cloudflare(prompt: str, w: int, h: int) -> bytes:
    acc, tok = get_keys(["CF_ACCOUNT_ID"]), get_keys(["CF_API_TOKEN"])
    if not acc or not tok:
        raise RuntimeError("sem CF_ACCOUNT_ID/CF_API_TOKEN")
    base = f"https://api.cloudflare.com/client/v4/accounts/{acc[0]}/ai/run/"
    hd = {"Authorization": f"Bearer {tok[0]}"}
    r = requests.post(base + "@cf/black-forest-labs/flux-1-schnell", headers=hd, json={"prompt": prompt[:2000], "steps": 6}, timeout=120)
    if r.status_code == 200:
        try:
            from ..tools.skills3 import b64_decode_loose
            return b64_decode_loose(r.json()["result"]["image"])
        except Exception:  # noqa: BLE001
            pass
    r = requests.post(base + "@cf/stabilityai/stable-diffusion-xl-base-1.0", headers=hd,
                      json={"prompt": prompt[:900], "width": min(w, 1024), "height": min(h, 1024)}, timeout=120)
    if r.status_code != 200 or not r.headers.get("content-type", "").startswith("image"):
        raise RuntimeError(f"cloudflare {r.status_code}: {r.text[:120]}")
    return r.content


def _huggingface(prompt: str, w: int, h: int) -> bytes:
    keys = get_keys(["HF_TOKEN"])
    if not keys:
        raise RuntimeError("sem HF_TOKEN")
    r = requests.post("https://router.huggingface.co/hf-inference/models/black-forest-labs/FLUX.1-schnell",
                      headers={"Authorization": f"Bearer {keys[0]}"}, json={"inputs": prompt}, timeout=120)
    if r.status_code != 200:
        raise RuntimeError(f"huggingface {r.status_code}: {r.text[:100]}")
    return r.content


def _local(prompt: str, w: int, h: int) -> bytes:
    from ..tools.skills3 import b64_decode_loose
    url = cfg.get("image.local_url", "http://127.0.0.1:7860").rstrip("/")
    body = {"prompt": prompt[:1200], "negative_prompt": cfg.get("image.local_negative", "lowres, bad anatomy, extra fingers, watermark, text, blurry"),
            "width": min(w, 1024), "height": min(h, 1024), "steps": int(cfg.get("image.local_steps", 24)), "cfg_scale": 6.5,
            "sampler_name": "Euler a", "batch_size": 1}
    try:
        r = requests.post(url + "/sdapi/v1/txt2img", json=body, timeout=600)
    except requests.ConnectionError:
        raise RuntimeError(f"não achei o Stable Diffusion em {url}. Abra o Automatic1111/Forge com o argumento --api")
    if r.status_code != 200:
        raise RuntimeError(f"local {r.status_code}: {r.text[:120]}")
    return b64_decode_loose(r.json()["images"][0])


def _perchance(prompt: str, w: int, h: int, n: int = 1) -> list[bytes]:
    from . import perchance
    return perchance.generate(prompt, n)


ENGINES = {"perchance": _perchance, "pollinations": _pollinations, "horde": _horde, "together": _together,
           "cloudflare": _cloudflare, "huggingface": _huggingface, "local": _local}


def engines_status() -> list[dict]:
    out = []
    for k, (name, desc, keys) in INFO.items():
        miss = _need(keys)
        out.append({"id": k, "name": name, "desc": desc, "ready": not miss, "missing": miss})
    return out


def _save(data: bytes, k: int = 0) -> str:
    ext = "png" if data[:4] == b"\x89PNG" else "webp" if data[:4] == b"RIFF" else "jpg"
    fname = f"flora_{int(time.time() * 1000)}_{k}.{ext}"
    (IMG_DIR / fname).write_bytes(data)
    return fname


def guard(prompt: str) -> None:
    if _MINOR.search(prompt) and _SEXUAL.search(prompt):
        raise RuntimeError("Não gero imagens sexuais envolvendo menores, em nenhum motor.")


def generate_many(prompt: str, n: int = 1, engine: str | None = None, nsfw: bool | None = None) -> list[str]:
    """Gera n imagens e devolve os nomes de arquivo em data/images. engine=None usa a configuração ('auto' = ordem de image.order)."""
    guard(prompt)
    if nsfw is not None:
        cfg.set("image.nsfw", bool(nsfw))
    w, h = cfg.get("image.width", 1024), cfg.get("image.height", 1024)
    choice = engine or cfg.get("image.engine", "auto")
    order = [e for e in cfg.get("image.order", list(ENGINES)) if e in ENGINES]
    order += [e for e in ENGINES if e not in order]            # motores novos entram no fim da lista salva
    if choice == "auto" and "local" in order:                  # o do seu PC só entra se estiver ligado
        try:
            requests.get(cfg.get("image.local_url", "http://127.0.0.1:7860").rstrip("/") + "/sdapi/v1/options", timeout=1.5)
        except requests.RequestException:
            order.remove("local")
    if choice != "auto" and choice in ENGINES:
        order = [choice] + ([e for e in order if e != choice] if cfg.get("image.fallback", True) and not engine else [])
    errs = []
    for name in order:
        miss = _need(INFO[name][2])
        if miss:
            errs.append(f"{INFO[name][0]}: falta {', '.join(miss)}")
            continue
        try:
            if name == "perchance":
                datas = ENGINES[name](prompt, w, h, n)
            else:
                datas = [ENGINES[name](prompt, w, h) for _ in range(max(1, n))]
            return [_save(d, k) for k, d in enumerate(datas)]
        except Exception as e:  # noqa: BLE001
            errs.append(f"{INFO[name][0]}: {str(e)[:130]}")
    raise RuntimeError("Nenhum gerador funcionou -> " + " | ".join(errs))


def generate(prompt: str) -> str:
    return generate_many(prompt, 1)[0]


def test_engine(name: str) -> dict:
    """Gera uma imagem pequena de teste e diz, em português, se o motor funciona."""
    if name not in ENGINES:
        return {"ok": False, "error": "motor desconhecido"}
    miss = _need(INFO[name][2])
    if miss:
        return {"ok": False, "error": "falta a chave " + ", ".join(miss)}
    t0 = time.time()
    try:
        if name == "horde":
            m = horde_models(True)
            if not m:
                return {"ok": False, "error": "AI Horde sem nenhum worker online agora"}
        data = ENGINES[name]("a small red apple on a table, simple", 512, 512, *([1] if name == "perchance" else []))
        data = data[0] if isinstance(data, list) else data
        return {"ok": True, "seconds": round(time.time() - t0, 1), "file": _save(data, 99)}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": str(e)[:240], "seconds": round(time.time() - t0, 1)}
