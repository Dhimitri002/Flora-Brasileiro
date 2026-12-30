"""Diagnóstico de voz: diz exatamente em que ponto a fala ou a escuta quebra, em português."""
from __future__ import annotations

import asyncio
import shutil

from .config import cfg, get_keys
from .providers import audio_utils, stt, tts


def _step(name: str, ok: bool, detail: str = "", fix: str = "") -> dict:
    return {"name": name, "ok": ok, "detail": detail, "fix": fix}


def mic_test(seconds: float = 1.6) -> dict:
    try:
        import numpy as np
        import sounddevice as sd
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": f"biblioteca de áudio ausente: {e}"}
    dev = cfg.get("voice.mic_device")
    try:
        sr = 16000
        rec = sd.rec(int(seconds * sr), samplerate=sr, channels=1, dtype="float32", device=dev if dev not in (None, "") else None)
        sd.wait()
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": str(e)[:200]}
    x = rec[:, 0]
    rms, peak = float(np.sqrt(np.mean(x ** 2))), float(np.max(np.abs(x)))
    if peak < 0.003:
        tip = "O microfone está mudo ou é o dispositivo errado. Veja o microfone padrão do Windows e a permissão de microfone para apps."
    elif rms < 0.01:
        tip = "Sinal bem fraco. Aumente o volume do microfone no Windows (Som → Entrada) ou chegue mais perto."
    elif peak > 0.98:
        tip = "O som está estourando. Diminua o ganho do microfone."
    else:
        tip = "O microfone está captando bem."
    return {"ok": True, "rms": round(rms, 4), "peak": round(peak, 3), "tip": tip}


async def voice_report(app) -> list[dict]:
    out: list[dict] = []
    ff = audio_utils.ffmpeg_exe()
    out.append(_step("ffmpeg (conversão de áudio)", bool(ff and (shutil.which(ff) or __import__("os").path.exists(ff))), str(ff),
                     "Rode o instalador de novo (pacote imageio-ffmpeg). Sem ele a Flora usa o player do Windows como alternativa."))
    try:
        from importlib.metadata import version as _v
        ev = _v("edge-tts")
        okv = int(ev.split(".")[0]) >= 7
        out.append(_step("Versão do edge-tts", okv, ev, "Versões antigas levam erro 403 da Microsoft e a voz principal some. Atualize: pip install -U edge-tts (a atualização 1.5 faz isso sozinha)."))
    except Exception:  # noqa: BLE001
        out.append(_step("Versão do edge-tts", False, "não instalado", "pip install -U edge-tts"))
    try:
        import miniaudio  # noqa: F401
        out.append(_step("Decodificador de áudio (miniaudio)", True, "ok"))
    except Exception:  # noqa: BLE001
        out.append(_step("Decodificador de áudio (miniaudio)", False, "não instalado", "pip install miniaudio (a atualização 1.5 instala)."))
    # som sai?
    try:
        await asyncio.to_thread(app.player.beep)
        out.append(_step("Saída de som (você ouviu um bipe?)", True, "tocou um bipe curto", "Se não ouviu: confira o dispositivo de saída padrão e o volume do Windows."))
    except Exception as e:  # noqa: BLE001
        out.append(_step("Saída de som", False, str(e)[:150], "Selecione a saída de áudio padrão no Windows."))
    # vozes
    for eng in dict.fromkeys([*cfg.get("tts.chain", ["edge", "gtts", "sapi", "system"]), *(["sapi"] if __import__("os").name == "nt" else [])]):
        try:
            data, mime = await asyncio.wait_for(_one(eng), 25)
            out.append(_step(f"Voz '{eng}'", len(data) > 800, f"{len(data)} bytes ({mime})"))
        except Exception as e:  # noqa: BLE001
            hint = {"edge": "Precisa de internet (serviço da Microsoft). Se há firewall/antivírus, libere o Python.",
                    "gtts": "Precisa de internet (Google).", "sapi": "Voz do Windows (SAPI): instale uma voz em português em Configurações → Hora e idioma → Fala.", "system": "pyttsx3: instale uma voz em português nas configurações de idioma."}.get(eng, "")
            out.append(_step(f"Voz '{eng}'", False, str(e)[:150], hint))
    # tocar de verdade pela cadeia
    try:
        data, mime = await tts.synthesize("Oi! Se você está me ouvindo, a voz está funcionando.", None, None)
        await asyncio.to_thread(app.player.play, data, True)
        out.append(_step("Falar de ponta a ponta", True, f"voz usada: {tts.last_engine}" + (f"; {app.player.last_error}" if app.player.last_error else "")))
    except Exception as e:  # noqa: BLE001
        out.append(_step("Falar de ponta a ponta", False, str(e)[:200], "Veja os itens acima: o primeiro que falhou é a causa."))
    out.append(_step("Voz ligada nas configurações", bool(cfg.get("tts.enabled", True)), "", "Ligue 'Falar em voz alta' em IA e Voz → Voz."))
    # escuta
    keys = len(get_keys(["GROQ_API_KEY"]))
    out.append(_step("Reconhecimento de voz", bool(keys) or True, f"Groq: {keys} chave(s); local: {cfg.get('stt.local_model')}",
                     "Sem chave do Groq ela usa o Whisper local (mais lento, baixa o modelo na 1ª vez)." if not keys else ""))
    m = await asyncio.to_thread(mic_test)
    out.append(_step("Microfone", bool(m.get("ok") and m.get("peak", 0) > 0.003), m.get("tip") or m.get("error", ""),
                     "Escolha o microfone certo em IA e Voz → Escuta."))
    v = app.voice
    out.append(_step("Escuta contínua ligada", bool(v and v.running), (v.error if v else "") or "", "Ligue 'Escuta por microfone' em IA e Voz → Escuta."))
    return out


async def _one(engine: str):
    """Sintetiza forçando um motor específico da cadeia."""
    old = list(cfg.get("tts.chain"))
    try:
        cfg.set("tts.chain", [engine], save=False)
        tts._cooldown.clear()
        return await tts.synthesize("Teste de voz.", None, None)
    finally:
        cfg.set("tts.chain", old, save=False)
