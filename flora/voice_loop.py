"""Escuta contínua do microfone (sounddevice) com detecção de voz por energia adaptativa.

- pre-roll de 0,35 s (não corta a primeira sílaba);
- reinicia sozinho se o microfone cair (watchdog com recuo);
- publica o nível do microfone para a interface.
"""
from __future__ import annotations

import asyncio
import collections
import threading
import time

import numpy as np

from .config import cfg
from .providers import audio_utils

RATE = 16000
BLOCK = 512  # 32 ms


class VoiceLoop:
    def __init__(self, app) -> None:
        self.app = app
        self.running = False
        self.active_until = 0.0
        self._t: threading.Thread | None = None
        self.level = 0.0
        self.error = ""

    def start(self) -> None:
        if self.running:
            return
        self.running = True
        self._t = threading.Thread(target=self._supervise, daemon=True, name="flora-mic")
        self._t.start()
        self.app.bus.emit("voice_state", enabled=True)

    def stop(self) -> None:
        self.running = False
        self.app.bus.emit("voice_state", enabled=False)

    def _supervise(self) -> None:
        delay = 2.0
        while self.running:
            t0 = time.time()
            self._run()
            if not self.running:
                break
            delay = 2.0 if time.time() - t0 > 30 else min(delay * 2, 60)
            self.app.bus.emit("log", level="warn", text=f"microfone caiu, tentando de novo em {int(delay)}s ({self.error})")
            time.sleep(delay)

    def _run(self) -> None:
        try:
            import sounddevice as sd
        except Exception as e:  # noqa: BLE001
            self.error = f"instale sounddevice: {e}"
            self.app.bus.emit("log", level="error", text=f"microfone indisponível ({self.error})")
            self.running = False
            return
        noise, frames, silent, recording = 200.0, [], 0, False
        pre = collections.deque(maxlen=14)         # ~0,45 s (não corta a primeira sílaba)
        max_silent = int(cfg.get("voice.silence_s", 0.8) / (BLOCK / RATE))
        sens = float(cfg.get("voice.sensitivity", 2.6))
        barge_on = bool(cfg.get("voice.barge_in", True))
        barge_sens = float(cfg.get("voice.barge_sens", 1.9))     # quão mais alto que o eco da própria voz
        barge_need = max(4, int(float(cfg.get("voice.barge_ms", 280)) / 1000 / (BLOCK / RATE)))
        tick, calib, hp_prev_x, hp_prev_y = 0, 0, 0.0, 0.0
        echo, barge_run, was_playing, play_blocks = 0.0, 0, False, 0
        try:
            with sd.InputStream(samplerate=RATE, channels=1, dtype="int16", blocksize=BLOCK,
                                device=cfg.get("voice.mic_device")) as stream:
                self.error = ""
                while self.running:
                    data, _ = stream.read(BLOCK)
                    a = data[:, 0]
                    # filtro passa-alta (tira zumbido/vento < ~80 Hz) -> energia mais confiável
                    x = a.astype(np.float32)
                    y = np.empty_like(x)
                    px, py = hp_prev_x, hp_prev_y
                    alpha = 0.97
                    for i in range(len(x)):
                        py = alpha * (py + x[i] - px)
                        px = x[i]
                        y[i] = py
                    hp_prev_x, hp_prev_y = px, py
                    rms = float(np.sqrt(np.mean(y ** 2)))
                    self.level = rms
                    tick += 1
                    if tick % 10 == 0:
                        self.app.bus.emit("mic_level", level=min(1.0, rms / 6000.0), recording=recording)
                    if calib < 30:                      # ~1 s de calibração do ruído de fundo ao ligar
                        noise = noise * 0.8 + rms * 0.2 if calib else rms
                        calib += 1
                        continue
                    playing = False
                    try:
                        playing = bool(self.app.player.is_playing)
                    except Exception:  # noqa: BLE001
                        pass
                    if playing:
                        # ela está falando: mede o eco da própria voz e só deixa VOCÊ interromper se falar mais alto
                        if not was_playing:
                            echo, barge_run, play_blocks, frames = rms, 0, 0, []
                        play_blocks += 1
                        pre.append(a.copy())
                        if play_blocks <= 8:
                            echo = max(echo * 0.9 + rms * 0.1, noise)
                        else:
                            thr_b = max(500.0, noise * sens * 1.2, echo * barge_sens)
                            barge_run = barge_run + 1 if rms > thr_b else max(0, barge_run - 2)
                            if barge_on and barge_run >= barge_need:
                                self.app.stop_speaking()       # corta a fala na hora
                                self.app.bus.emit("log", level="info", text="você falou: interrompi a fala")
                                frames = list(pre)
                                recording, silent, barge_run = True, 0, 0
                                playing = False
                                was_playing = False
                                continue
                            echo = echo * 0.995 + min(rms, echo * 1.3) * 0.005
                        was_playing = True
                        continue
                    was_playing = False
                    if self.app.busy() and not recording:
                        pre.clear()
                        continue                         # pensando / Discord falando
                    thr = max(350.0, noise * sens)
                    if rms > thr:
                        if not recording:
                            frames = list(pre)
                        recording, silent = True, 0
                        frames.append(a.copy())
                    elif recording:
                        frames.append(a.copy())
                        silent += 1
                        if silent > max_silent:
                            pcm = np.concatenate(frames)
                            recording, frames, silent = False, [], 0
                            if len(pcm) > RATE * 0.5:
                                wav = audio_utils.pcm_to_wav(self._condition(pcm))
                                if self.app.loop:
                                    asyncio.run_coroutine_threadsafe(self.app.handle_voice(wav), self.app.loop)
                    else:
                        noise = max(60.0, noise * 0.98 + rms * 0.02)
                        pre.append(a.copy())
                    if len(frames) > RATE / BLOCK * 25:      # limite de 25 s
                        frames, recording = [], False
        except Exception as e:  # noqa: BLE001
            self.error = str(e)[:120]

    @staticmethod
    def _condition(pcm: np.ndarray) -> bytes:
        """Normaliza o volume (pico em ~-3 dB) e tira o nível DC: o Whisper erra bem menos com áudio baixinho."""
        x = pcm.astype(np.float32)
        x -= float(np.mean(x))
        peak = float(np.max(np.abs(x))) or 1.0
        gain = min(8.0, 0.7 * 32767.0 / peak)
        if gain > 1.15:
            x *= gain
        return np.clip(x, -32768, 32767).astype(np.int16).tobytes()
