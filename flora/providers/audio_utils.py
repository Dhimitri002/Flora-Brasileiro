"""Utilidades de áudio: conversão (ffmpeg embutido), player local e limpeza de texto para fala."""
from __future__ import annotations

import io
import os
import re
import subprocess
import threading
import wave

_EMOJI = re.compile("[\U0001F300-\U0001FAFF\U00002600-\U000027BF\U0001F000-\U0001F2FF\uFE0F\u200d]+", re.U)


def ffmpeg_exe() -> str:
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return "ffmpeg"


def to_wav16k(data: bytes) -> bytes:
    """Converte qualquer áudio (webm/ogg/mp3/wav) para WAV 16 kHz mono PCM."""
    p = subprocess.run([ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-i", "pipe:0",
                        "-ac", "1", "-ar", "16000", "-f", "wav", "pipe:1"],
                       input=data, capture_output=True, timeout=60)
    if p.returncode != 0:
        raise RuntimeError("ffmpeg falhou: " + p.stderr.decode(errors="ignore")[:200])
    return p.stdout


def pcm_to_wav(pcm: bytes, rate: int = 16000, channels: int = 1) -> bytes:
    bio = io.BytesIO()
    with wave.open(bio, "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm)
    return bio.getvalue()


def clean_for_speech(text: str) -> str:
    """Remove tags, asteriscos de roleplay, emojis, links e markdown antes de falar."""
    t = re.sub(r"<[^>]+>", "", text)
    t = re.sub(r"\*[^*\n]{0,80}\*", "", t)            # *suspira*
    t = re.sub(r"https?://\S+", "", t)
    t = re.sub(r"[`#>_~]+", "", t)
    t = re.sub(r"(?<=\d)\s*\*\s*(?=\d)", " vezes ", t)
    t = t.replace("*", "")
    t = _EMOJI.sub("", t)
    return re.sub(r"\s+", " ", t).strip()


class Player:
    """Toca áudio no PC sem depender de pygame (que não compila em Pythons novos).

    Windows: converte para WAV com o ffmpeg embutido e toca com winsound (nativo).
    Outros: pygame se existir, senão ffplay/afplay/aplay.
    Pode ser interrompido; is_playing deixa o microfone pausar enquanto ela fala.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._until = 0.0
        self._proc = None
        self._tmp: list[str] = []

    @property
    def is_playing(self) -> bool:
        import time
        if self._proc is not None and self._proc.poll() is None:
            return True
        return time.time() < self._until

    def _to_wav(self, data: bytes) -> bytes:
        p = subprocess.run([ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-i", "pipe:0",
                            "-ac", "1", "-ar", "24000", "-f", "wav", "pipe:1"],
                           input=data, capture_output=True, timeout=60,
                           creationflags=0x08000000 if os.name == "nt" else 0)
        if p.returncode != 0:
            raise RuntimeError("ffmpeg: " + p.stderr.decode(errors="ignore")[:150])
        return p.stdout

    def _decode_wav(self, data: bytes) -> bytes:
        """mp3/wav/ogg/flac -> WAV 24 kHz mono. Tenta miniaudio (só pip, sem ffmpeg) e depois ffmpeg."""
        if data[:4] == b"RIFF":
            return data
        errs = []
        try:
            import miniaudio
            dec = miniaudio.decode(data, output_format=miniaudio.SampleFormat.SIGNED16, nchannels=1, sample_rate=24000)
            return pcm_to_wav(bytes(dec.samples), 24000, 1)
        except Exception as e:  # noqa: BLE001
            errs.append(f"miniaudio: {str(e)[:80]}")
        try:
            return self._to_wav(data)
        except Exception as e:  # noqa: BLE001
            errs.append(f"ffmpeg: {str(e)[:80]}")
        raise RuntimeError(" | ".join(errs))

    last_backend = ""

    def play(self, data: bytes, block: bool = True) -> None:
        import time
        with self._lock:
            if os.name == "nt":
                import tempfile
                import winsound
                try:
                    wav = self._decode_wav(data)
                    with wave.open(io.BytesIO(wav)) as w:
                        dur = w.getnframes() / float(w.getframerate())
                    f = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
                    f.write(wav)
                    f.close()
                    self._tmp.append(f.name)
                    for old in self._tmp[:-3]:          # limpa temporários antigos
                        try:
                            os.remove(old)
                        except OSError:
                            pass
                    self._tmp = self._tmp[-3:]
                    self._until = time.time() + dur + 0.2
                    # SND_MEMORY + SND_ASYNC não é permitido no Windows: toca de arquivo
                    winsound.PlaySound(f.name, winsound.SND_FILENAME | winsound.SND_ASYNC)
                    self.last_backend = "winsound"
                except Exception as e:  # noqa: BLE001
                    self.last_error = f"winsound/decodificação falhou ({str(e)[:140]}); tentando o player do Windows"
                    return self._play_ps(data, block)
            else:
                import shutil
                import tempfile
                wav = self._decode_wav(data)
                f = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
                f.write(wav)
                f.close()
                exe = next((c for c in (["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet"], ["afplay"], ["aplay", "-q"])
                            if shutil.which(c[0])), None)
                if not exe:
                    return
                self._proc = subprocess.Popen(exe + [f.name])
                self._until = 0
        if block:
            while self.is_playing:
                time.sleep(0.05)

    last_error = ""

    def _play_ps(self, data: bytes, block: bool) -> None:
        import tempfile
        import time
        f = tempfile.NamedTemporaryFile(suffix=".wav" if data[:4] == b"RIFF" else ".mp3", delete=False)
        f.write(data)
        f.close()
        self._tmp.append(f.name)
        script = ("Add-Type -AssemblyName presentationCore; $p=New-Object System.Windows.Media.MediaPlayer; "
                  f"$p.Open([uri]'{f.name}'); $p.Volume=1; Start-Sleep -Milliseconds 400; $p.Play(); "
                  "$t=0; while(-not $p.NaturalDuration.HasTimeSpan -and $t -lt 30){Start-Sleep -Milliseconds 100;$t++}; "
                  "if($p.NaturalDuration.HasTimeSpan){Start-Sleep -Milliseconds ([int]$p.NaturalDuration.TimeSpan.TotalMilliseconds+300)}; $p.Close()")
        self._proc = subprocess.Popen(["powershell", "-NoProfile", "-NonInteractive", "-Command", script], creationflags=0x08000000)
        self._until = 0
        if block:
            while self.is_playing:
                time.sleep(0.05)

    def beep(self) -> None:
        """Tom curto para testar se o som sai (WAV gerado na hora, sem ffmpeg)."""
        import math
        import struct
        import tempfile
        sr = 22050
        frames = b"".join(struct.pack("<h", int(9000 * math.sin(2 * math.pi * 660 * i / sr) * min(1, i / 800, (sr // 3 - i) / 800))) for i in range(sr // 3))
        f = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
        with wave.open(f, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(sr)
            w.writeframes(frames)
        if os.name == "nt":
            import winsound
            winsound.PlaySound(f.name, winsound.SND_FILENAME)
        else:
            import shutil
            exe = next((c for c in (["aplay", "-q"], ["afplay"], ["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet"]) if shutil.which(c[0])), None)
            if exe:
                subprocess.run(exe + [f.name], timeout=5)

    def stop(self) -> None:
        self._until = 0
        if os.name == "nt":
            try:
                import winsound
                winsound.PlaySound(None, winsound.SND_PURGE)
            except Exception:  # noqa: BLE001
                pass
        elif self._proc is not None and self._proc.poll() is None:
            self._proc.terminate()
