"""Reconhecimento de fala: Groq Whisper (grátis na nuvem) ou faster-whisper local (offline).

Melhorias de qualidade:
- prompt de contexto (nome da Flora/dono) para o Whisper acertar o nome;
- temperatura 0 e verbose_json para descartar trechos sem fala (no_speech_prob);
- filtro de alucinações típicas do Whisper em silêncio ("Tchau.", "Obrigado.", "Legendas pela...").
"""
from __future__ import annotations

import io
import re
import unicodedata
import wave

import requests

from ..config import cfg, get_keys

_local_model = None

HALLUCINATIONS = {
    "tchau", "obrigado", "obrigada", "tchau tchau", "ate a proxima", "ate mais", "valeu", "e ai", "oi",
    "legendas pela comunidade amara.org", "legendas", "inscreva se no canal", "se inscreva", "ate o proximo video",
    "obrigado por assistir", "tchau obrigado", "hum", "ah", "uh", "ahn", "ok", "e isso", "ta", "tá",
    "musica", "aplausos", "risos", "silencio", "...", "minha mamae sabe", "minha mamãe sabe",
}
_HALL_SUBSTR = ("amara.org", "legendas pela", "legenda adriana", "transcrição", "subtitles by", "thanks for watching",
                "inscreva-se", "inscreva se", "deixe seu like")


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFD", s.lower())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9 ]+", " ", s).strip()


def is_hallucination(text: str) -> bool:
    t = _norm(text)
    if not t:
        return True
    low = text.lower()
    if any(x in low for x in _HALL_SUBSTR):
        return True
    if cfg.get("stt.filter_hallucinations", True) and t in {_norm(h) for h in HALLUCINATIONS}:
        return True
    words = t.split()
    if len(words) >= 4 and len(set(words)) == 1:      # "não não não não"
        return True
    return False


def _bias_prompt() -> str:
    from ..engines import persona
    name = persona.load()["name"]
    owner = cfg.get("owner_name", "")
    return f"Conversa em português do Brasil com a assistente {name}. Dono: {owner}. Comandos: abrir, tocar, pesquisar, volume."


def _groq(wav: bytes, language: str) -> str:
    keys = get_keys(["GROQ_API_KEY"])
    if not keys:
        raise RuntimeError("sem GROQ_API_KEY")
    last = ""
    for k in keys:
        r = requests.post("https://api.groq.com/openai/v1/audio/transcriptions",
                          headers={"Authorization": f"Bearer {k}"}, timeout=45,
                          files={"file": ("a.wav", wav, "audio/wav")},
                          data={"model": cfg.get("stt.groq_model", "whisper-large-v3-turbo"),
                                "language": language, "response_format": "verbose_json",
                                "temperature": "0", "prompt": _bias_prompt()})
        if r.status_code == 200:
            j = r.json()
            segs = j.get("segments") or []
            if segs:
                good = [s for s in segs if s.get("no_speech_prob", 0) < 0.6 and s.get("avg_logprob", 0) > -1.3]
                return " ".join(s.get("text", "").strip() for s in good).strip()
            return (j.get("text") or "").strip()
        last = f"{r.status_code} {r.text[:100]}"
    raise RuntimeError("groq stt: " + last)


def _local(wav: bytes, language: str) -> str:
    global _local_model
    import numpy as np
    from faster_whisper import WhisperModel
    if _local_model is None:
        _local_model = WhisperModel(cfg.get("stt.local_model", "small"), device="auto", compute_type="int8")
    with wave.open(io.BytesIO(wav)) as w:
        audio = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
    segs, _ = _local_model.transcribe(audio, language=language, vad_filter=True, temperature=0.0,
                                      initial_prompt=_bias_prompt(), no_speech_threshold=0.6,
                                      condition_on_previous_text=False)
    return " ".join(s.text.strip() for s in segs).strip()


def _mime(wav: bytes) -> str:
    return "audio/wav"


def _gemini(wav: bytes, language: str) -> str:
    import base64
    keys = get_keys(["GEMINI_API_KEY"])
    if not keys:
        raise RuntimeError("sem GEMINI_API_KEY")
    last = ""
    body = {"contents": [{"parts": [
        {"text": "Transcreva fielmente o áudio em português do Brasil. Responda SÓ com a transcrição, sem comentários. "
                 "Se não houver fala humana clara, responda exatamente: [SEM FALA]. " + _bias_prompt()},
        {"inline_data": {"mime_type": "audio/wav", "data": base64.b64encode(wav).decode()}}]}],
        "generationConfig": {"temperature": 0, "maxOutputTokens": 400}}
    for k in keys:
        for model in (cfg.get("stt.gemini_model", "gemini-2.5-flash"), "gemini-2.0-flash"):
            r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                              headers={"x-goog-api-key": k}, json=body, timeout=40)
            if r.status_code == 200:
                try:
                    t = r.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
                except (KeyError, IndexError):
                    return ""
                return "" if "SEM FALA" in t.upper() else t
            last = f"{r.status_code} {r.text[:90]}"
    raise RuntimeError("gemini stt: " + last)


def _mistral(wav: bytes, language: str) -> str:
    keys = get_keys(["MISTRAL_API_KEY"])
    if not keys:
        raise RuntimeError("sem MISTRAL_API_KEY")
    last = ""
    for k in keys:
        r = requests.post("https://api.mistral.ai/v1/audio/transcriptions", headers={"Authorization": f"Bearer {k}"}, timeout=45,
                          files={"file": ("a.wav", wav, "audio/wav")},
                          data={"model": cfg.get("stt.mistral_model", "voxtral-mini-latest"), "language": language})
        if r.status_code == 200:
            return (r.json().get("text") or "").strip()
        last = f"{r.status_code} {r.text[:90]}"
    raise RuntimeError("mistral stt: " + last)


def _cloudflare(wav: bytes, language: str) -> str:
    import base64
    acc, tok = get_keys(["CF_ACCOUNT_ID"]), get_keys(["CF_API_TOKEN"])
    if not acc or not tok:
        raise RuntimeError("sem CF_ACCOUNT_ID / CF_API_TOKEN")
    r = requests.post(f"https://api.cloudflare.com/client/v4/accounts/{acc[0]}/ai/run/@cf/openai/whisper-large-v3-turbo",
                      headers={"Authorization": f"Bearer {tok[0]}"}, timeout=45,
                      json={"audio": base64.b64encode(wav).decode(), "language": language})
    if r.status_code != 200:
        raise RuntimeError(f"cloudflare stt: {r.status_code} {r.text[:90]}")
    return ((r.json().get("result") or {}).get("text") or "").strip()


def _huggingface(wav: bytes, language: str) -> str:
    keys = get_keys(["HF_TOKEN"])
    if not keys:
        raise RuntimeError("sem HF_TOKEN")
    last = ""
    for k in keys:
        r = requests.post("https://router.huggingface.co/hf-inference/models/openai/whisper-large-v3-turbo",
                          headers={"Authorization": f"Bearer {k}", "Content-Type": "audio/wav"}, data=wav, timeout=60)
        if r.status_code == 200:
            return (r.json().get("text") or "").strip()
        last = f"{r.status_code} {r.text[:90]}"
    raise RuntimeError("huggingface stt: " + last)


def _deepgram(wav: bytes, language: str) -> str:
    keys = get_keys(["DEEPGRAM_API_KEY"])
    if not keys:
        raise RuntimeError("sem DEEPGRAM_API_KEY")
    r = requests.post("https://api.deepgram.com/v1/listen", params={"model": "nova-3", "language": "pt-BR" if language == "pt" else language, "smart_format": "true"},
                      headers={"Authorization": f"Token {keys[0]}", "Content-Type": "audio/wav"}, data=wav, timeout=45)
    if r.status_code != 200:
        raise RuntimeError(f"deepgram stt: {r.status_code} {r.text[:90]}")
    try:
        return r.json()["results"]["channels"][0]["alternatives"][0]["transcript"].strip()
    except (KeyError, IndexError):
        return ""


ENGINES = {"gemini": _gemini, "mistral": _mistral, "cloudflare": _cloudflare, "huggingface": _huggingface,
           "deepgram": _deepgram, "groq": _groq, "local": _local}
DEFAULT_CHAIN = ["gemini", "mistral", "cloudflare", "huggingface", "deepgram", "groq", "local"]
_cool: dict[str, float] = {}      # motor -> até quando pular (depois de falhar)


def engines_status() -> list[dict]:
    need = {"gemini": ["GEMINI_API_KEY"], "mistral": ["MISTRAL_API_KEY"], "cloudflare": ["CF_ACCOUNT_ID", "CF_API_TOKEN"],
            "huggingface": ["HF_TOKEN"], "deepgram": ["DEEPGRAM_API_KEY"], "groq": ["GROQ_API_KEY"], "local": []}
    return [{"id": k, "ready": all(get_keys([n]) for n in v) if v else True, "needs": v} for k, v in need.items()]


def transcribe(wav16k: bytes) -> str:
    import time
    lang = cfg.get("stt.language", "pt")
    errs = []
    chain = [n for n in cfg.get("stt.chain", DEFAULT_CHAIN) if n in ENGINES]
    now = time.time()
    ready = {e["id"] for e in engines_status() if e["ready"]}
    for name in [n for n in chain if n in ready and _cool.get(n, 0) <= now] or [n for n in chain if n in ready] or chain:
        try:
            text = ENGINES[name](wav16k, lang)
            _cool.pop(name, None)
            return "" if is_hallucination(text) else text
        except Exception as e:  # noqa: BLE001
            _cool[name] = time.time() + 45          # não insiste num motor que acabou de falhar
            errs.append(f"{name}: {e}")
    raise RuntimeError("STT falhou -> " + " | ".join(errs))
