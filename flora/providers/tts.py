"""Síntese de voz em cadeia: Edge TTS (neural, grátis) -> gTTS -> voz do sistema (SAPI/pyttsx3).

- Prosódia por emoção (alegre/triste/brava) via rate/pitch do Edge.
- Volume configurável (tts.volume, 0-200 %).
- Cada motor que falha é pulado por alguns segundos (cooldown), então a próxima fala não espera timeout.
"""
from __future__ import annotations

import asyncio
import os
import tempfile
import time

from ..config import cfg
from .audio_utils import clean_for_speech

_cooldown: dict[str, float] = {}
last_engine = ""
last_error = ""

# Ajuste de entonação por expressão (soma ao rate/pitch configurados)
PROSODY = {
    "happy": (8, 6), "excited": (14, 10), "sad": (-10, -8), "angry": (6, -4),
    "sleepy": (-14, -8), "shy": (-4, 3), "surprised": (6, 12), "neutral": (0, 0),
}


def _num(s: str, unit: str) -> int:
    try:
        return int(str(s).replace(unit, "").replace("+", "") or 0)
    except ValueError:
        return 0


def _prosody(expression: str | None) -> tuple[str, str, str]:
    r = _num(cfg.get("tts.rate", "+0%"), "%")
    p = _num(cfg.get("tts.pitch", "+0Hz"), "Hz")
    dr, dp = PROSODY.get(expression or "neutral", (0, 0)) if cfg.get("tts.emotion_prosody", True) else (0, 0)
    vol = int(cfg.get("tts.volume", 100)) - 100
    return f"{r + dr:+d}%", f"{p + dp:+d}Hz", f"{vol:+d}%"


async def _edge(text: str, expression: str | None, voice: str | None = None) -> tuple[bytes, str]:
    import edge_tts
    rate, pitch, vol = _prosody(expression)
    comm = edge_tts.Communicate(text, voice or cfg.get("tts.voice", "pt-BR-FranciscaNeural"),
                                rate=rate, pitch=pitch, volume=vol)
    buf = bytearray()
    async for chunk in comm.stream():
        if chunk["type"] == "audio":
            buf.extend(chunk["data"])
    if not buf:
        raise RuntimeError("edge-tts devolveu áudio vazio")
    return bytes(buf), "audio/mpeg"


def _gtts(text: str) -> tuple[bytes, str]:
    from gtts import gTTS
    import io
    bio = io.BytesIO()
    gTTS(text=text, lang=cfg.get("tts.gtts_lang", "pt"), tld=cfg.get("tts.gtts_tld", "com.br")).write_to_fp(bio)
    data = bio.getvalue()
    if not data:
        raise RuntimeError("gTTS vazio")
    return data, "audio/mpeg"


def _pyttsx3(text: str) -> tuple[bytes, str]:
    import pyttsx3
    eng = pyttsx3.init()
    try:   # prefere uma voz em português, se houver
        for v in eng.getProperty("voices"):
            if "pt" in (str(v.id) + str(getattr(v, "languages", ""))).lower() or "portug" in str(v.name).lower():
                eng.setProperty("voice", v.id)
                break
    except Exception:  # noqa: BLE001
        pass
    fd, path = tempfile.mkstemp(suffix=".wav")
    os.close(fd)
    try:
        eng.save_to_file(text, path)
        eng.runAndWait()
        with open(path, "rb") as f:
            data = f.read()
        if not data:
            raise RuntimeError("pyttsx3 vazio")
        return data, "audio/wav"
    finally:
        try:
            os.remove(path)
        except OSError:
            pass


def _sapi(text: str) -> tuple[bytes, str]:
    """Voz do Windows (SAPI) via PowerShell: não depende de nenhuma biblioteca Python nem de ffmpeg."""
    if os.name != "nt":
        raise RuntimeError("SAPI só existe no Windows")
    import subprocess
    fd, path = tempfile.mkstemp(suffix=".wav")
    os.close(fd)
    env = dict(os.environ, FLORA_TTS_TEXT=text, FLORA_TTS_OUT=path)
    ps = ("Add-Type -AssemblyName System.Speech; $s=New-Object System.Speech.Synthesis.SpeechSynthesizer; "
          "try{$s.SelectVoiceByHints('NotSet','NotSet',0,[Globalization.CultureInfo]'pt-BR')}catch{}; "
          "$s.Rate=1; $s.SetOutputToWaveFile($env:FLORA_TTS_OUT); $s.Speak($env:FLORA_TTS_TEXT); $s.Dispose()")
    try:
        p = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], env=env, capture_output=True, timeout=40,
                           creationflags=0x08000000)
        data = open(path, "rb").read() if os.path.exists(path) else b""
        if p.returncode != 0 or len(data) < 100:
            raise RuntimeError("SAPI falhou: " + (p.stderr or b"").decode(errors="ignore")[:150])
        return data, "audio/wav"
    finally:
        try:
            os.remove(path)
        except OSError:
            pass


def _wav(pcm: bytes, rate: int = 24000) -> bytes:
    import struct
    return (b"RIFF" + struct.pack("<I", 36 + len(pcm)) + b"WAVEfmt " + struct.pack("<IHHIIHH", 16, 1, 1, rate, rate * 2, 2, 16)
            + b"data" + struct.pack("<I", len(pcm)) + pcm)


def _streamelements(text: str) -> tuple[bytes, str]:
    import requests
    r = requests.get("https://api.streamelements.com/kappa/v2/speech", timeout=20,
                     params={"voice": cfg.get("tts.se_voice", "Camila"), "text": text[:500]})
    if r.status_code != 200 or len(r.content) < 500:
        raise RuntimeError(f"HTTP {r.status_code}")
    return r.content, "audio/mpeg"


def _elevenlabs(text: str) -> tuple[bytes, str]:
    import requests
    from ..config import get_keys
    k = get_keys(["ELEVENLABS_API_KEY"])
    if not k:
        raise RuntimeError("sem ELEVENLABS_API_KEY")
    vid = cfg.get("tts.elevenlabs_voice", "EXAVITQu4vr4xnSDxMaL")
    r = requests.post(f"https://api.elevenlabs.io/v1/text-to-speech/{vid}", timeout=40,
                      headers={"xi-api-key": k[0], "accept": "audio/mpeg"},
                      json={"text": text[:2500], "model_id": cfg.get("tts.elevenlabs_model", "eleven_multilingual_v2")})
    if r.status_code != 200:
        raise RuntimeError(f"HTTP {r.status_code} {r.text[:100]}")
    return r.content, "audio/mpeg"


def _openai(text: str) -> tuple[bytes, str]:
    import requests
    from ..config import get_keys
    k = get_keys(["OPENAI_API_KEY"])
    if not k:
        raise RuntimeError("sem OPENAI_API_KEY")
    r = requests.post("https://api.openai.com/v1/audio/speech", timeout=40, headers={"Authorization": "Bearer " + k[0]},
                      json={"model": cfg.get("tts.openai_model", "tts-1"), "voice": cfg.get("tts.openai_voice", "nova"),
                            "input": text[:3500], "response_format": "mp3"})
    if r.status_code != 200:
        raise RuntimeError(f"HTTP {r.status_code} {r.text[:100]}")
    return r.content, "audio/mpeg"


def _gemini(text: str) -> tuple[bytes, str]:
    import base64
    import requests
    from ..config import get_keys
    k = get_keys(["GEMINI_API_KEY"])
    if not k:
        raise RuntimeError("sem GEMINI_API_KEY")
    model = cfg.get("tts.gemini_model", "gemini-2.5-flash-preview-tts")
    r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent", timeout=60,
                      headers={"x-goog-api-key": k[0]},
                      json={"contents": [{"parts": [{"text": text[:2500]}]}],
                            "generationConfig": {"responseModalities": ["AUDIO"],
                                                 "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": cfg.get("tts.gemini_voice", "Kore")}}}}})
    if r.status_code != 200:
        raise RuntimeError(f"HTTP {r.status_code} {r.text[:100]}")
    part = r.json()["candidates"][0]["content"]["parts"][0]["inlineData"]
    return _wav(base64.b64decode(part["data"])), "audio/wav"


def _gcloud(text: str) -> tuple[bytes, str]:
    import base64
    import requests
    from ..config import get_keys
    k = get_keys(["GOOGLE_TTS_API_KEY"])
    if not k:
        raise RuntimeError("sem GOOGLE_TTS_API_KEY")
    voice = cfg.get("tts.gcloud_voice", "pt-BR-Neural2-A")
    r = requests.post("https://texttospeech.googleapis.com/v1/text:synthesize", params={"key": k[0]}, timeout=30,
                      json={"input": {"text": text[:4500]}, "voice": {"languageCode": voice[:5], "name": voice},
                            "audioConfig": {"audioEncoding": "MP3"}})
    if r.status_code != 200:
        raise RuntimeError(f"HTTP {r.status_code} {r.text[:100]}")
    return base64.b64decode(r.json()["audioContent"]), "audio/mpeg"


# id -> (nome, descrição, chaves necessárias)
INFO = {
    "edge": ("Edge TTS", "voz neural da Microsoft, grátis, a mais natural sem chave", []),
    "streamelements": ("StreamElements (Polly)", "grátis e sem chave; vozes Camila, Vitória, Ricardo", []),
    "gtts": ("Google Tradutor", "grátis, voz mais robótica", []),
    "gemini": ("Gemini TTS", "vozes expressivas, usa sua chave do Gemini", ["GEMINI_API_KEY"]),
    "elevenlabs": ("ElevenLabs", "a mais realista; plano grátis com cota mensal", ["ELEVENLABS_API_KEY"]),
    "openai": ("OpenAI TTS", "vozes nova/shimmer/alloy…, paga", ["OPENAI_API_KEY"]),
    "gcloud": ("Google Cloud TTS", "vozes Neural2/Chirp, 1 milhão de caracteres grátis/mês", ["GOOGLE_TTS_API_KEY"]),
    "sapi": ("Voz do Windows (SAPI)", "offline, instalada no Windows", []),
    "system": ("Voz do sistema (pyttsx3)", "offline", []),
}
ENGINES = tuple(INFO)
FUNCS = {"streamelements": _streamelements, "elevenlabs": _elevenlabs, "openai": _openai, "gemini": _gemini, "gcloud": _gcloud}


def available() -> dict:
    from ..config import get_keys
    out = {}
    for name, mod in (("edge", "edge_tts"), ("gtts", "gtts"), ("sapi", "subprocess"), ("system", "pyttsx3")):
        if name == "sapi":
            out[name] = os.name == "nt"
            continue
        try:
            __import__(mod)
            out[name] = True
        except Exception:  # noqa: BLE001
            out[name] = False
    for name in FUNCS:
        out[name] = all(get_keys([k]) for k in INFO[name][2])
    return out


def engines_info() -> list[dict]:
    av = available()
    return [{"id": k, "name": v[0], "desc": v[1], "keys": v[2], "ready": bool(av.get(k))} for k, v in INFO.items()]


async def synthesize(text: str, expression: str | None = None, voice: str | None = None, engine: str | None = None) -> tuple[bytes, str]:
    """Retorna (bytes_do_áudio, mime). Levanta RuntimeError se todos os motores falharem."""
    global last_engine, last_error
    text = clean_for_speech(text)
    if not text:
        text = "Pronto."
    chain = [e for e in cfg.get("tts.chain", ["edge", "streamelements", "gtts", "sapi", "system"]) if e in ENGINES]
    for extra in ("streamelements", "sapi"):                      # reservas sempre presentes
        if extra not in chain and (extra != "sapi" or os.name == "nt"):
            chain.append(extra)
    pref = engine or cfg.get("tts.engine", "auto")
    only = bool(engine) or not cfg.get("tts.fallback", True)
    if pref in ENGINES:
        chain = [pref] if only else [pref] + [e for e in chain if e != pref]
    errs = []
    now = time.time()
    # motores em cooldown vão para o fim
    if not only:
        chain.sort(key=lambda e: _cooldown.get(e, 0) > now)
    for eng in chain:
        try:
            if eng == "edge":
                res = await asyncio.wait_for(_edge(text, expression, voice), 20)
            elif eng == "sapi":
                res = await asyncio.wait_for(asyncio.to_thread(_sapi, text), 45)
            elif eng in FUNCS:
                res = await asyncio.wait_for(asyncio.to_thread(FUNCS[eng], text), 60)
            elif eng == "gtts":
                res = await asyncio.wait_for(asyncio.to_thread(_gtts, text), 20)
            else:
                res = await asyncio.wait_for(asyncio.to_thread(_pyttsx3, text), 30)
            last_engine, last_error = eng, ""
            return res
        except Exception as e:  # noqa: BLE001
            msg = f"{eng}: {type(e).__name__} {str(e)[:80]}"
            errs.append(msg)
            _cooldown[eng] = time.time() + 45
    last_error = " | ".join(errs)
    raise RuntimeError("TTS falhou -> " + last_error)


def split_sentences(text: str, max_len: int = 220) -> list[str]:
    """Divide em frases para falar em pipeline (a primeira sai logo, o resto sintetiza enquanto toca)."""
    import re
    text = clean_for_speech(text)
    parts = re.split(r"(?<=[.!?…])\s+|\n+", text)
    out, cur = [], ""
    for p in parts:
        p = p.strip()
        if not p:
            continue
        if cur and len(cur) + len(p) < 60:      # junta frases muito curtas
            cur += " " + p
            continue
        if cur:
            out.append(cur)
        cur = p
    if cur:
        out.append(cur)
    final = []
    for s in out:
        while len(s) > max_len:
            cut = s.rfind(",", 0, max_len)
            cut = cut if cut > 60 else s.rfind(" ", 0, max_len)
            cut = cut if cut > 0 else max_len
            final.append(s[:cut + 1].strip())
            s = s[cut + 1:].strip()
        if s:
            final.append(s)
    return final


_voices_cache: dict = {"t": 0, "v": []}


async def list_voices(locale: str = "pt-BR") -> list[dict]:
    if _voices_cache["v"] and time.time() - _voices_cache["t"] < 3600:
        return _voices_cache["v"]
    import edge_tts
    voices = await edge_tts.list_voices()
    res = [{"name": v["ShortName"], "gender": v["Gender"], "locale": v["Locale"]}
           for v in voices if v["Locale"].lower().startswith(locale[:2].lower())]
    res.sort(key=lambda v: (not v["locale"].startswith("pt-BR"), v["name"]))
    _voices_cache.update(t=time.time(), v=res)
    return res
