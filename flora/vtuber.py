"""Corpo de VTuber da Flora, via API pública do VTube Studio (ws://127.0.0.1:8001).

A Flora entra no VTube Studio como um *plugin* (você clica em "Permitir" uma vez) e passa a:
- mexer a boca de verdade junto com o áudio que ela fala (lipsync por envelope de volume);
- trocar de expressão conforme a emoção (feliz, raiva, amor, triste, surpresa...) usando as hotkeys/expressões do SEU modelo;
- fazer movimentos: respirar, piscar, balançar, acenar, negar, rir, dançar... (sequências próprias ou hotkeys do modelo);
- ficar posicionada num canto da tela (mexe a janela do VTube Studio no Windows e o modelo dentro dela).

Tudo é opcional e só fala com o VTube Studio no seu próprio PC (127.0.0.1).
"""
from __future__ import annotations

import asyncio
import json
import math
import os
import random
import re
import sys
import time
import unicodedata
import uuid
import wave
import io
from typing import Any

from .config import DATA, cfg, read_json, write_json

TOKEN_FILE = DATA / "vts_token.json"
ANIMS_FILE = DATA / "vtuber_anims.json"
PLUGIN = "Flora"
DEVELOPER = "Loborgy Studios"
STEAM_APPID = "1325860"          # VTube Studio na Steam

EXPRESSION_SLOTS = ["neutral", "happy", "love", "angry", "sad", "surprised", "curious", "sleepy", "shy", "laugh"]
SLOT_LABEL = {"neutral": "Normal", "happy": "Feliz", "love": "Amor", "angry": "Raiva", "sad": "Triste",
              "surprised": "Surpresa", "curious": "Curiosa", "sleepy": "Sono", "shy": "Tímida", "laugh": "Rindo"}
_GUESS = {
    "happy": ["happy", "feliz", "smile", "sorri", "alegr", "joy", "glad"],
    "love": ["love", "amor", "heart", "coracao", "kiss", "beijo", "in love", "apaixon"],
    "angry": ["angry", "raiva", "anger", "mad", "irrit", "furious", "bravo"],
    "sad": ["sad", "triste", "cry", "chor", "tear", "lagrim"],
    "surprised": ["surpris", "surpres", "shock", "susto", "wow", "astonish"],
    "curious": ["curio", "think", "pens", "hmm", "question"],
    "sleepy": ["sleep", "sono", "tired", "cansad", "yawn", "bocej"],
    "shy": ["shy", "timid", "vergonh", "blush", "corad", "embarrass"],
    "laugh": ["laugh", "risada", "rir", "lol", "haha"],
    "neutral": ["neutral", "normal", "default", "reset", "padrao"],
}

# Parâmetros de rastreamento padrão do VTube Studio (o modelo precisa tê-los ligados)
P_MOUTH, P_SMILE = "MouthOpen", "MouthSmile"
ANGLE = ("FaceAngleX", "FaceAngleY", "FaceAngleZ")

# Sequências prontas: lista de (tempo_s, {param: valor}); entre os pontos a Flora interpola.
BUILTIN: dict[str, dict] = {
    "acenar": {"steps": [(0, {"FaceAngleY": 0}), (.25, {"FaceAngleY": -12}), (.55, {"FaceAngleY": 4}), (.85, {"FaceAngleY": -10}), (1.2, {"FaceAngleY": 0})]},
    "negar": {"steps": [(0, {"FaceAngleX": 0}), (.2, {"FaceAngleX": 14}), (.5, {"FaceAngleX": -14}), (.8, {"FaceAngleX": 12}), (1.1, {"FaceAngleX": 0})]},
    "inclinar": {"steps": [(0, {"FaceAngleZ": 0}), (.35, {"FaceAngleZ": 14, "FaceAngleX": 4}), (1.4, {"FaceAngleZ": 14, "FaceAngleX": 4}), (1.8, {"FaceAngleZ": 0, "FaceAngleX": 0})]},
    "balancar": {"steps": [(0, {"FaceAngleZ": 0}), (.5, {"FaceAngleZ": 10, "FaceAngleX": 6}), (1, {"FaceAngleZ": -10, "FaceAngleX": -6}), (1.5, {"FaceAngleZ": 10, "FaceAngleX": 6}), (2, {"FaceAngleZ": 0, "FaceAngleX": 0})]},
    "dancar": {"loop": 4, "steps": [(0, {"FaceAngleZ": 0, "FaceAngleX": 0, "FaceAngleY": 0}), (.3, {"FaceAngleZ": 14, "FaceAngleX": 8, "FaceAngleY": -6}),
                                   (.6, {"FaceAngleZ": 0, "FaceAngleX": 0, "FaceAngleY": 6}), (.9, {"FaceAngleZ": -14, "FaceAngleX": -8, "FaceAngleY": -6}), (1.2, {"FaceAngleZ": 0, "FaceAngleX": 0, "FaceAngleY": 0})]},
    "rir": {"steps": [(0, {"MouthOpen": 0, "MouthSmile": 1}), (.15, {"MouthOpen": .8, "MouthSmile": 1, "FaceAngleY": 6}), (.3, {"MouthOpen": .2, "MouthSmile": 1, "FaceAngleY": -2}),
                      (.45, {"MouthOpen": .8, "MouthSmile": 1, "FaceAngleY": 6}), (.6, {"MouthOpen": .2, "MouthSmile": 1, "FaceAngleY": -2}), (.8, {"MouthOpen": .6, "MouthSmile": 1, "FaceAngleY": 4}), (1.1, {"MouthOpen": 0, "MouthSmile": .6, "FaceAngleY": 0})]},
    "surpresa": {"steps": [(0, {"EyeOpenLeft": 1, "EyeOpenRight": 1, "Brows": .5}), (.12, {"EyeOpenLeft": 1, "EyeOpenRight": 1, "Brows": 1, "MouthOpen": .7, "FaceAngleY": 8}), (1.1, {"Brows": 1, "MouthOpen": .5, "FaceAngleY": 8}), (1.5, {"Brows": .5, "MouthOpen": 0, "FaceAngleY": 0})]},
    "timida": {"steps": [(0, {"FaceAngleZ": 0, "FaceAngleY": 0}), (.4, {"FaceAngleZ": 12, "FaceAngleY": -10, "EyeRightX": .8, "EyeLeftX": .8}), (1.8, {"FaceAngleZ": 12, "FaceAngleY": -10, "EyeRightX": .8, "EyeLeftX": .8}), (2.3, {"FaceAngleZ": 0, "FaceAngleY": 0, "EyeRightX": 0, "EyeLeftX": 0})]},
    "olhar_lado": {"steps": [(0, {"EyeRightX": 0, "EyeLeftX": 0}), (.2, {"EyeRightX": 1, "EyeLeftX": 1, "FaceAngleX": 10}), (1.2, {"EyeRightX": 1, "EyeLeftX": 1, "FaceAngleX": 10}), (1.6, {"EyeRightX": 0, "EyeLeftX": 0, "FaceAngleX": 0})]},
    "bocejar": {"steps": [(0, {"MouthOpen": 0, "EyeOpenLeft": 1, "EyeOpenRight": 1}), (.5, {"MouthOpen": 1, "EyeOpenLeft": .1, "EyeOpenRight": .1, "FaceAngleY": 8}), (1.6, {"MouthOpen": 1, "EyeOpenLeft": .1, "EyeOpenRight": .1, "FaceAngleY": 8}), (2.2, {"MouthOpen": 0, "EyeOpenLeft": 1, "EyeOpenRight": 1, "FaceAngleY": 0})]},
}
# Quando as hotkeys do modelo não existem, a expressão vira uma "pose" de parâmetros padrão.
EXPR_PARAMS = {
    "neutral": {}, "happy": {"MouthSmile": .9, "Brows": .3}, "love": {"MouthSmile": 1, "Brows": .4, "FaceAngleZ": 6},
    "angry": {"MouthSmile": 0, "Brows": -1, "FaceAngry": 1}, "sad": {"MouthSmile": 0, "Brows": -.7, "FaceAngleY": -6},
    "surprised": {"Brows": 1, "EyeOpenLeft": 1, "EyeOpenRight": 1}, "curious": {"FaceAngleZ": 8, "Brows": .5},
    "sleepy": {"EyeOpenLeft": .3, "EyeOpenRight": .3, "FaceAngleY": -5}, "shy": {"MouthSmile": .4, "FaceAngleY": -6, "FaceAngleZ": 6},
    "laugh": {"MouthSmile": 1, "Brows": .5},
}
EXPR_ALIAS = {"neutral": "neutral", "happy": "happy", "love": "love", "angry": "angry", "sad": "sad", "surprised": "surprised",
              "feliz": "happy", "alegre": "happy", "amor": "love", "apaixonada": "love", "raiva": "angry", "brava": "angry", "triste": "sad",
              "surpresa": "surprised", "curiosa": "curious", "sono": "sleepy", "timida": "shy", "tímida": "shy", "rindo": "laugh", "normal": "neutral"}


def _norm(s: str) -> str:
    return unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower().strip()


def envelope(wav: bytes, fps: int = 30) -> list[float]:
    """Volume do áudio (0..1) a cada 1/fps s, para mexer a boca no ritmo da fala."""
    with wave.open(io.BytesIO(wav)) as w:
        ch, sw, rate = w.getnchannels(), w.getsampwidth(), w.getframerate()
        raw = w.readframes(w.getnframes())
    if sw != 2:
        return []
    import numpy as np
    a = np.frombuffer(raw, dtype=np.int16).astype(np.float32)
    if ch > 1:
        a = a.reshape(-1, ch).mean(axis=1)
    hop = max(1, rate // fps)
    n = len(a) // hop
    if n <= 0:
        return []
    r = np.sqrt((a[:n * hop].reshape(n, hop) ** 2).mean(axis=1))
    ref = float(np.percentile(r, 92)) or 1.0
    e = np.clip(r / ref, 0, 1.0) ** 0.8
    out = []
    prev = 0.0
    for v in e:                                   # sobe rápido, desce devagar (boca não "pisca")
        prev = v if v > prev else prev * 0.6 + v * 0.4
        out.append(float(prev))
    return out


class VTuber:
    def __init__(self, app) -> None:
        self.app = app
        self.ws = None
        self.connected = False
        self.authed = False
        self.status = "desligado"
        self.error = ""
        self.model: dict = {}
        self.models: list[dict] = []
        self.hotkeys: list[dict] = []
        self.params: list[str] = []
        self._pending: dict[str, asyncio.Future] = {}
        self._task: asyncio.Task | None = None
        self._tick_task: asyncio.Task | None = None
        self._env: list[float] = []
        self._env_t0 = 0.0
        self._speaking = False
        self._expr = "neutral"
        self._expr_active: tuple[str, str] | None = None      # (tipo, arquivo/id) da expressão ligada
        self._gestures: list[dict] = []
        self._next_blink = time.time() + 2
        self._blink_t0 = 0.0
        self._phase = random.random() * 10
        self._seq_params: dict[str, float] = {}
        self._last_react = 0.0
        self.loop: asyncio.AbstractEventLoop | None = None
        app.bus.subscribe(self._on_event)

    # ------------------------------------------------------------- configuração
    @property
    def enabled(self) -> bool:
        return bool(cfg.get("vtuber.enabled", False))

    def url(self) -> str:
        return f"ws://{cfg.get('vtuber.host', '127.0.0.1')}:{int(cfg.get('vtuber.port', 8001))}"

    def info(self) -> dict:
        return {"enabled": self.enabled, "connected": self.connected, "authed": self.authed, "status": self.status, "error": self.error,
                "model": self.model, "models": self.models, "hotkeys": self.hotkeys, "slots": [{"id": s, "label": SLOT_LABEL[s]} for s in EXPRESSION_SLOTS],
                "mapping": self.mapping(), "expression": self._expr, "anims": self.anim_list(), "url": self.url(), "params": self.params[:80]}

    # ------------------------------------------------------------ ciclo de vida
    def start(self, loop: asyncio.AbstractEventLoop) -> None:
        self.loop = loop
        if self._task and not self._task.done():
            return
        self._task = loop.create_task(self._run())

    def stop(self) -> None:
        for t in (self._task, self._tick_task):
            if t and not t.done():
                t.cancel()
        self._task = self._tick_task = None
        self.connected = self.authed = False
        self.status = "desligado"

    async def _run(self) -> None:
        delay = 3.0
        while self.enabled:
            try:
                import websockets
                self.status = "conectando ao VTube Studio..."
                async with websockets.connect(self.url(), max_size=8_000_000, ping_interval=None, open_timeout=4) as ws:
                    self.ws = ws
                    self.connected = True
                    reader = asyncio.ensure_future(self._reader(ws))
                    try:
                        await self._authenticate()
                        await self.refresh()
                        self.status = "conectada" + (f" — modelo: {self.model.get('modelName')}" if self.model.get("modelName") else "")
                        self.error = ""
                        delay = 3.0
                        self.app.bus.emit("vtuber", connected=True, model=self.model.get("modelName", ""))
                        self._tick_task = asyncio.ensure_future(self._tick())
                        await reader                       # fica aqui até a conexão cair
                    finally:
                        reader.cancel()
                        if self._tick_task:
                            self._tick_task.cancel()
            except asyncio.CancelledError:
                raise
            except Exception as e:  # noqa: BLE001
                self.error = self._friendly(e)
                self.status = "aguardando o VTube Studio"
            self.connected = self.authed = False
            self.ws = None
            for fut in self._pending.values():
                if not fut.done():
                    fut.set_exception(ConnectionError("desconectado"))
            self._pending.clear()
            self.app.bus.emit("vtuber", connected=False)
            await asyncio.sleep(delay)
            delay = min(delay * 1.5, 20)
        self.status = "desligado"

    @staticmethod
    def _friendly(e: Exception) -> str:
        s = f"{type(e).__name__}: {e}"
        if "Connect call failed" in s or "refused" in s.lower() or "10061" in s or isinstance(e, (TimeoutError, OSError)):
            return "VTube Studio fechado ou com a API desligada (ative 'Start API' nas configurações dele)."
        return s[:200]

    async def _reader(self, ws) -> None:
        async for raw in ws:
            try:
                m = json.loads(raw)
            except ValueError:
                continue
            fut = self._pending.pop(m.get("requestID", ""), None)
            if fut and not fut.done():
                fut.set_result(m)

    async def call(self, mtype: str, data: dict | None = None, timeout: float = 8.0) -> dict:
        if not self.ws:
            raise ConnectionError("VTube Studio não conectado")
        rid = uuid.uuid4().hex[:12]
        fut = asyncio.get_running_loop().create_future()
        self._pending[rid] = fut
        await self.ws.send(json.dumps({"apiName": "VTubeStudioPublicAPI", "apiVersion": "1.0", "requestID": rid,
                                       "messageType": mtype, "data": data or {}}))
        try:
            m = await asyncio.wait_for(fut, timeout)
        finally:
            self._pending.pop(rid, None)
        if m.get("messageType") == "APIError":
            raise RuntimeError((m.get("data") or {}).get("message", "erro da API"))
        return m.get("data") or {}

    async def _send_nowait(self, mtype: str, data: dict) -> None:
        if self.ws:
            await self.ws.send(json.dumps({"apiName": "VTubeStudioPublicAPI", "apiVersion": "1.0", "requestID": "t" + uuid.uuid4().hex[:8],
                                           "messageType": mtype, "data": data}))

    async def _authenticate(self) -> None:
        tok = (read_json(TOKEN_FILE, {}) or {}).get("token", "")
        if tok:
            try:
                r = await self.call("AuthenticationRequest", {"pluginName": PLUGIN, "pluginDeveloper": DEVELOPER, "authenticationToken": tok})
                if r.get("authenticated"):
                    self.authed = True
                    return
            except RuntimeError:
                pass
        self.status = "clique em PERMITIR na janela do VTube Studio"
        r = await self.call("AuthenticationTokenRequest", {"pluginName": PLUGIN, "pluginDeveloper": DEVELOPER}, timeout=75)
        tok = r.get("authenticationToken", "")
        if not tok:
            raise RuntimeError("o VTube Studio não deu permissão")
        write_json(TOKEN_FILE, {"token": tok})
        r = await self.call("AuthenticationRequest", {"pluginName": PLUGIN, "pluginDeveloper": DEVELOPER, "authenticationToken": tok})
        if not r.get("authenticated"):
            raise RuntimeError("autenticação recusada: " + str(r.get("reason", "")))
        self.authed = True

    async def refresh(self) -> None:
        try:
            self.model = await self.call("CurrentModelRequest")
        except Exception:  # noqa: BLE001
            self.model = {}
        try:
            self.models = (await self.call("AvailableModelsRequest")).get("availableModels", [])
        except Exception:  # noqa: BLE001
            self.models = []
        try:
            self.hotkeys = (await self.call("HotkeysInCurrentModelRequest", {})).get("availableHotkeys", [])
        except Exception:  # noqa: BLE001
            self.hotkeys = []
        try:
            d = await self.call("InputParameterListRequest")
            self.params = [p["name"] for p in (d.get("defaultParameters", []) + d.get("customParameters", []))]
        except Exception:  # noqa: BLE001
            self.params = []
        self._autofill_mapping()

    # ---------------------------------------------------------- mapa emoção -> hotkey
    def mapping(self) -> dict:
        return dict(cfg.get("vtuber.map", {}) or {})

    def _autofill_mapping(self) -> None:
        m = self.mapping()
        changed = False
        for slot in EXPRESSION_SLOTS:
            if m.get(slot):
                continue
            for h in self.hotkeys:
                n = _norm(h.get("name", ""))
                if any(k in n for k in _GUESS[slot]):
                    m[slot] = h["name"]
                    changed = True
                    break
        if changed:
            cfg.set("vtuber.map", m)

    def _find_hotkey(self, ref: str) -> dict | None:
        r = _norm(ref)
        for h in self.hotkeys:
            if h.get("hotkeyID") == ref or _norm(h.get("name", "")) == r:
                return h
        for h in self.hotkeys:
            if r and r in _norm(h.get("name", "")):
                return h
        return None

    async def trigger(self, ref: str) -> str:
        h = self._find_hotkey(ref)
        if not h:
            raise RuntimeError(f"não achei a hotkey '{ref}' no modelo")
        await self.call("HotkeyTriggerRequest", {"hotkeyID": h["hotkeyID"]})
        return h.get("name", ref)

    async def set_expression(self, slot: str, force: bool = False) -> str:
        slot = EXPR_ALIAS.get(_norm(slot), slot)
        if slot not in EXPRESSION_SLOTS:
            slot = "neutral"
        if slot == self._expr and not force:
            return slot
        self._expr = slot
        if not self.authed:
            return slot
        # desliga a expressão anterior
        prev, self._expr_active = self._expr_active, None
        try:
            if prev and prev[0] == "expfile":
                await self.call("ExpressionActivationRequest", {"expressionFile": prev[1], "active": False})
            elif prev and prev[0] == "toggle":
                await self.call("HotkeyTriggerRequest", {"hotkeyID": prev[1]})
        except Exception:  # noqa: BLE001
            pass
        ref = self.mapping().get(slot)
        h = self._find_hotkey(ref) if ref else None
        if h and slot != "neutral":
            try:
                if h.get("type") == "ToggleExpression" and h.get("file"):
                    await self.call("ExpressionActivationRequest", {"expressionFile": h["file"], "active": True})
                    self._expr_active = ("expfile", h["file"])
                else:
                    await self.call("HotkeyTriggerRequest", {"hotkeyID": h["hotkeyID"]})
                    if h.get("type") in ("ToggleExpression", "ToggleOnOff"):
                        self._expr_active = ("toggle", h["hotkeyID"])
            except Exception as e:  # noqa: BLE001
                self.error = str(e)[:120]
        return slot

    # ------------------------------------------------------------- animações
    def anim_list(self) -> list[dict]:
        out = [{"name": k, "kind": "pronta", "duration": v["steps"][-1][0] * v.get("loop", 1)} for k, v in BUILTIN.items()]
        for k, v in self.user_anims().items():
            out.append({"name": k, "kind": "sua", "duration": (v.get("steps") or [[0]])[-1][0] if v.get("steps") else 0, "hotkey": v.get("hotkey", "")})
        for h in self.hotkeys:
            if h.get("type") not in ("ToggleExpression",):
                out.append({"name": h["name"], "kind": "hotkey", "duration": 0, "hotkey": h["hotkeyID"], "type": h.get("type")})
        return out

    @staticmethod
    def user_anims() -> dict:
        r = read_json(ANIMS_FILE, {})
        return r if isinstance(r, dict) else {}

    @staticmethod
    def save_anim(name: str, anim: dict) -> None:
        name = re.sub(r"[^\w \-]", "", name).strip()[:40]
        if not name:
            raise ValueError("dê um nome")
        steps = anim.get("steps") or []
        clean = []
        for s in steps:
            if isinstance(s, dict):
                t, p = s.get("t", 0), s.get("p", {})
            else:
                t, p = s[0], s[1]
            clean.append([float(t), {str(k): float(v) for k, v in p.items()}])
        clean.sort(key=lambda x: x[0])
        if not clean and not anim.get("hotkey"):
            raise ValueError("coloque passos (steps) ou uma hotkey")
        d = VTuber.user_anims()
        d[name] = {"steps": clean, "hotkey": anim.get("hotkey", ""), "loop": int(anim.get("loop", 1) or 1)}
        write_json(ANIMS_FILE, d)

    @staticmethod
    def delete_anim(name: str) -> None:
        d = VTuber.user_anims()
        d.pop(name, None)
        write_json(ANIMS_FILE, d)

    async def animate(self, name: str) -> str:
        key = _norm(name).replace(" ", "_")
        allu = {_norm(k).replace(" ", "_"): (k, v) for k, v in self.user_anims().items()}
        if key in allu:
            real, a = allu[key]
            if a.get("hotkey"):
                try:
                    await self.trigger(a["hotkey"])
                except Exception as e:  # noqa: BLE001
                    self.error = str(e)[:120]
            if a.get("steps"):
                self._start_seq(a["steps"], int(a.get("loop", 1) or 1))
            return real
        alias = {"tchau": "acenar", "oi": "acenar", "sim": "acenar", "nao": "negar", "dancar": "dancar", "danca": "dancar", "balancar": "balancar",
                 "rir": "rir", "risada": "rir", "surpresa": "surpresa", "timida": "timida", "bocejo": "bocejar", "pensar": "inclinar", "duvida": "inclinar"}
        k2 = alias.get(key, key)
        if k2 in BUILTIN:
            b = BUILTIN[k2]
            self._start_seq(b["steps"], b.get("loop", 1))
            return k2
        h = self._find_hotkey(name)
        if h:
            await self.trigger(h["hotkeyID"])
            return h["name"]
        raise RuntimeError(f"não conheço a animação '{name}'")

    def _start_seq(self, steps, loop: int = 1) -> None:
        steps = [(float(s[0]), dict(s[1])) for s in steps]
        dur = steps[-1][0]
        self._gestures = [g for g in self._gestures if time.time() - g["t0"] < g["dur"]][-3:]
        self._gestures.append({"t0": time.time(), "steps": steps, "dur": dur * max(1, loop), "one": dur or 1.0})

    def _gesture_values(self, now: float) -> dict[str, float]:
        out: dict[str, float] = {}
        alive = []
        for g in self._gestures:
            t = now - g["t0"]
            if t >= g["dur"]:
                continue
            alive.append(g)
            t = t % g["one"] if g["one"] else t
            st = g["steps"]
            for i in range(len(st) - 1):
                if st[i][0] <= t <= st[i + 1][0]:
                    a, b = st[i], st[i + 1]
                    f = (t - a[0]) / max(1e-6, b[0] - a[0])
                    f = f * f * (3 - 2 * f)                   # suaviza
                    for k in set(a[1]) | set(b[1]):
                        v0, v1 = a[1].get(k, b[1].get(k, 0)), b[1].get(k, a[1].get(k, 0))
                        out[k] = out.get(k, 0) + (v0 + (v1 - v0) * f) if k in ANGLE else (v0 + (v1 - v0) * f)
                    break
        self._gestures = alive
        return out

    # --------------------------------------------------------------- fala
    def on_audio(self, wav_or_mp3: bytes) -> None:
        """Chamado logo antes de tocar um trecho de fala: calcula o envelope para a boca acompanhar."""
        if not self.enabled:
            return
        try:
            wav = wav_or_mp3
            if not wav[:4] == b"RIFF":
                wav = self.app.player._decode_wav(wav_or_mp3)
            env = envelope(wav)
        except Exception:  # noqa: BLE001
            env = []
        self._env = env
        self._env_t0 = time.time() + float(cfg.get("vtuber.lipsync_offset_ms", 90)) / 1000.0
        self._speaking = True
        if not env:                          # sem decodificar: mexe a boca "no chute", mas ainda parece falando
            self._env_t0 = time.time()
            self._env = [0.15 + 0.7 * abs(math.sin(i * 0.9)) * random.random() for i in range(300)]

    def _mouth(self, now: float) -> float:
        if not self._speaking or not self._env:
            return 0.0
        i = int((now - self._env_t0) * 30)
        if i < 0:
            return 0.0
        if i >= len(self._env):
            self._speaking = False
            return 0.0
        return min(1.0, self._env[i] * float(cfg.get("vtuber.mouth_gain", 1.25)))

    # ------------------------------------------------------------ eventos
    def _on_event(self, ev: dict) -> None:
        if not self.enabled or not self.loop:
            return
        t = ev.get("type")
        if t == "emotion":
            self.loop.call_soon_threadsafe(lambda: asyncio.ensure_future(self.set_expression(ev.get("expression", "neutral"))))
        elif t == "speech_start":
            txt = ev.get("text", "")
            self.loop.call_soon_threadsafe(lambda: self._react_to_text(txt))
        elif t == "speech_end":
            self._speaking = False

    def _react_to_text(self, text: str) -> None:
        now = time.time()
        if now - self._last_react < 2.5 or not cfg.get("vtuber.auto_gestures", True):
            return
        t = _norm(text)
        pick = None
        if re.search(r"\b(kkk+|haha+|rs rs|hehe|rsrs)\b", t):
            pick = "rir"
        elif re.search(r"\b(oi|ola|bom dia|boa tarde|boa noite|tchau|ate mais)\b", t[:40]):
            pick = "acenar"
        elif re.search(r"\b(nao|jamais|de jeito nenhum)\b", t[:30]):
            pick = "negar"
        elif re.search(r"\b(sim|claro|com certeza|pode deixar|obrigad[ao])\b", t[:30]):
            pick = "acenar"
        elif "?" in text[-60:]:
            pick = "inclinar"
        elif re.search(r"\b(nossa|caramba|uau|meu deus|serio)\b", t[:40]):
            pick = "surpresa"
        elif re.search(r"\b(te amo|amo voce|fofo|fofa)\b", t):
            pick = "timida"
        if pick:
            self._last_react = now
            asyncio.ensure_future(self._safe_anim(pick))

    async def _safe_anim(self, name: str) -> None:
        try:
            await self.animate(name)
        except Exception:  # noqa: BLE001
            pass

    # ------------------------------------------------------- injeção de parâmetros
    async def _tick(self) -> None:
        fps = 30
        base = 1 / fps
        while self.connected and self.authed:
            t0 = time.time()
            try:
                await self._send_nowait("InjectParameterDataRequest", {"faceFound": True, "mode": "set", "parameterValues": self._frame(t0)})
            except Exception:  # noqa: BLE001
                return
            await asyncio.sleep(max(0.005, base - (time.time() - t0)))

    def _frame(self, now: float) -> list[dict]:
        vals: dict[str, float] = {}
        cfgv = cfg.get
        ph = now + self._phase
        if cfgv("vtuber.idle", True):
            vals["FaceAngleX"] = math.sin(ph * 0.55) * 3.0
            vals["FaceAngleY"] = math.sin(ph * 0.8) * 1.8
            vals["FaceAngleZ"] = math.sin(ph * 0.4 + 1.3) * 2.2
        if cfgv("vtuber.blink", True):
            if now >= self._next_blink and not self._blink_t0:
                self._blink_t0 = now
                self._next_blink = now + random.uniform(2.2, 5.5)
            if self._blink_t0:
                p = (now - self._blink_t0) / 0.22
                if p >= 1:
                    self._blink_t0 = 0
                    eye = 1.0
                else:
                    eye = abs(p * 2 - 1)
                vals["EyeOpenLeft"] = vals["EyeOpenRight"] = eye
            else:
                vals["EyeOpenLeft"] = vals["EyeOpenRight"] = 1.0
        # pose de expressão quando o modelo não tem hotkey para ela
        slot = self._expr
        if slot != "neutral" and not (self.mapping().get(slot) and self._expr_active):
            for k, v in EXPR_PARAMS.get(slot, {}).items():
                vals[k] = vals.get(k, 0) + v if k in ANGLE else v
        mouth = self._mouth(now)
        if mouth > 0 or self._speaking:
            vals[P_MOUTH] = mouth
        for k, v in self._gesture_values(now).items():
            vals[k] = vals.get(k, 0) + v if k in ANGLE else v
        if self.params:                                   # só manda o que o modelo realmente tem
            vals = {k: v for k, v in vals.items() if k in self.params or k in ("FaceAngry",)}
        return [{"id": k, "value": float(v), "weight": 1.0} for k, v in vals.items()]

    # ------------------------------------------------------ modelo e janela
    async def load_model(self, model_id: str) -> None:
        await self.call("ModelLoadRequest", {"modelID": model_id}, timeout=30)
        await asyncio.sleep(1.5)
        await self.refresh()

    async def move_model(self, x: float, y: float, size: float | None = None, secs: float = 0.6) -> None:
        d: dict[str, Any] = {"timeInSeconds": secs, "valuesAreRelativeToModel": False, "positionX": x, "positionY": y}
        if size is not None:
            d["size"] = size
        await self.call("MoveModelRequest", d)

    def place(self, corner: str, width: int = 420, height: int = 640, margin: int = 12, topmost: bool = True) -> str:
        """Move a JANELA do VTube Studio para um canto da tela (Windows). Use fundo transparente no VTube Studio."""
        return place_window(corner, width, height, margin, topmost)

    def launch(self) -> str:
        if os.name == "nt":
            os.startfile(f"steam://rungameid/{STEAM_APPID}")   # type: ignore[attr-defined]
            return "Abrindo o VTube Studio pela Steam..."
        import subprocess
        subprocess.Popen(["xdg-open", f"steam://rungameid/{STEAM_APPID}"])
        return "Pedi à Steam para abrir o VTube Studio."


# ------------------------------------------------------------ janela (Windows)
def _find_vts_window():
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    found = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cb(hwnd, _):
        if user32.IsWindowVisible(hwnd):
            n = user32.GetWindowTextLengthW(hwnd)
            if n:
                buf = ctypes.create_unicode_buffer(n + 1)
                user32.GetWindowTextW(hwnd, buf, n + 1)
                if buf.value.lower().startswith("vtube studio"):
                    found.append(hwnd)
        return True
    user32.EnumWindows(cb, 0)
    return found[0] if found else None


def place_window(corner: str, w: int, h: int, margin: int, topmost: bool) -> str:
    if os.name != "nt":
        raise RuntimeError("Posicionar a janela só funciona no Windows.")
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    hwnd = _find_vts_window()
    if not hwnd:
        raise RuntimeError("Não achei a janela do VTube Studio aberta.")

    class MI(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]
    mi = MI()
    mi.cbSize = ctypes.sizeof(MI)
    mon = user32.MonitorFromWindow(hwnd, 2)
    user32.GetMonitorInfoW(mon, ctypes.byref(mi))
    L, T, R, B = mi.rcWork.left, mi.rcWork.top, mi.rcWork.right, mi.rcWork.bottom
    c = _norm(corner).replace(" ", "_")
    x = {"esquerda": L + margin, "direita": R - w - margin, "centro": (L + R - w) // 2}
    y = {"cima": T + margin, "baixo": B - h - margin, "meio": (T + B - h) // 2}
    hor = "direita" if "direita" in c or "right" in c else "esquerda" if "esquerda" in c or "left" in c else "centro"
    ver = "cima" if "sup" in c or "cima" in c or "top" in c else "meio" if "meio" in c and hor == "centro" else "baixo"
    user32.ShowWindow(hwnd, 9)                                   # restaura se minimizada
    user32.SetWindowPos(hwnd, -1 if topmost else -2, x[hor], y[ver], w, h, 0x0040)
    return f"VTube Studio no canto {ver} {hor} ({w}x{h})."
