"""FloraApp: junta todos os motores, ferramentas, Discord, voz e servidor web."""
from __future__ import annotations

import asyncio
import random
import threading
import time
import uuid
from collections import OrderedDict

from .brain import Brain
from .config import cfg
from .discord_service import DiscordService
from .engines.emotion import EmotionEngine
from .engines.game import GameCompanion
from .engines.memory import MemoryEngine
from .engines.thoughts import ThoughtEngine
from .engines import persona
from .events import EventBus
from .engines import wake
from .providers import audio_utils, stt, tts
from .providers.llm import LLMRouter
from .tools import register_all
from .tools.mcp_client import MCPManager
from .tools.registry import Ctx, ToolRegistry


class FloraApp:
    def __init__(self) -> None:
        self.loop: asyncio.AbstractEventLoop | None = None
        self.ready = threading.Event()
        self.bus = EventBus()
        self.llm = LLMRouter()
        self.memory = MemoryEngine()
        self.emotion = EmotionEngine(self.bus)
        self.thoughts = ThoughtEngine(self)
        self.player = audio_utils.Player()
        self.tools = ToolRegistry(self)
        from .engines.intent import IntentRouter
        self.intent = IntentRouter(self)
        self.brain = Brain(self)
        self.game = GameCompanion(self)
        self.discord = DiscordService(self)
        self.mcp = MCPManager(self)
        self.voice = None
        from .homekit_bridge import HomeKitBridge
        self.homekit = HomeKitBridge(self)
        from .vtuber import VTuber
        self.vtuber = VTuber(self)
        from .stage import Stage
        self.stage = Stage(self)
        self._speak_gen = 0
        self._speak_lock = asyncio.Lock()
        self.audio_cache: "OrderedDict[str, tuple[bytes, str]]" = OrderedDict()
        self.started = time.time()
        register_all(self.tools)

    # ------------------------------------------------------------ utilidades
    def busy(self) -> bool:
        return self.brain.busy_flag or self.player.is_playing or self.discord.speaking

    def _cache_audio(self, data: bytes, mime: str) -> str:
        aid = uuid.uuid4().hex[:10]
        self.audio_cache[aid] = (data, mime)
        while len(self.audio_cache) > 20:
            self.audio_cache.popitem(last=False)
        return aid

    async def synth(self, text: str, expression: str | None = None) -> str | None:
        """Gera áudio e devolve um id (servido em /audio/<id>). Usado por celular/Discord."""
        if not cfg.get("tts.enabled", True):
            return None
        try:
            data, mime = await tts.synthesize(text, expression or self.emotion.expression())
        except Exception as e:  # noqa: BLE001
            self.bus.emit("log", level="warn", text=str(e))
            return None
        return self._cache_audio(data, mime)

    def stop_speaking(self) -> None:
        self._speak_gen += 1
        self.player.stop()
        self.bus.emit("speech_end")

    async def speak(self, text: str, local: bool = True) -> str | None:
        """Fala no alto-falante do PC em pipeline: a 1ª frase sai logo e as outras são
        sintetizadas enquanto a anterior toca. Chamar de novo interrompe a fala anterior."""
        if not cfg.get("tts.enabled", True):
            return None
        sentences = tts.split_sentences(text) or ["Pronto."]
        self._speak_gen += 1
        gen = self._speak_gen
        expr = self.emotion.expression()
        self.player.stop()
        if not local:
            return await self.synth(text, expr)
        async with self._speak_lock:
            if gen != self._speak_gen:
                return None
            self.bus.emit("speech_start", text=text, expression=expr)
            tasks = [asyncio.ensure_future(tts.synthesize(s, expr)) for s in sentences[:2]]
            nxt = 2
            try:
                for i in range(len(sentences)):
                    try:
                        data, _mime = await tasks[i]
                    except Exception as e:  # noqa: BLE001
                        self.bus.emit("log", level="warn", text=f"voz: {e}")
                        self.bus.emit("toast", level="error", text="Flora não conseguiu falar: " + str(e)[:160])
                        break
                    if nxt < len(sentences):
                        tasks.append(asyncio.ensure_future(tts.synthesize(sentences[nxt], expr)))
                        nxt += 1
                    if gen != self._speak_gen:
                        break
                    try:
                        self.vtuber.on_audio(data)
                        await asyncio.to_thread(self.player.play, data, True)
                    except Exception as e:  # noqa: BLE001
                        self.bus.emit("log", level="warn", text=f"player: {e}")
                        self.bus.emit("toast", level="error", text="Erro ao tocar áudio: " + str(e)[:160])
                        break
                    if gen != self._speak_gen:
                        break
            finally:
                for t in tasks:
                    if not t.done():
                        t.cancel()
                if gen == self._speak_gen:
                    self.bus.emit("speech_end")
        return "ok"

    # ------------------------------------------------------------------ voz
    async def handle_voice(self, wav16k: bytes, source: str = "voice") -> None:
        """Áudio do microfone local: transcreve, filtra alucinações, aplica palavra de ativação."""
        try:
            text = await asyncio.to_thread(stt.transcribe, wav16k)
        except Exception as e:  # noqa: BLE001
            self.bus.emit("log", level="warn", text=str(e))
            return
        if not text or len(text.strip()) < 2:
            return
        v = self.voice
        now = time.time()
        in_window = bool(v and now <= v.active_until)
        woke, rest = wake.detect(text)
        if cfg.get("voice.wake_required", True) and not woke and not in_window:
            self.bus.emit("heard", text=text, accepted=False)
            return
        self.bus.emit("heard", text=text, accepted=True)
        if v:
            v.active_until = now + cfg.get("voice.conversation_window_s", 25)
        if self.player.is_playing and woke:        # interromper com a palavra de ativação
            self.stop_speaking()
        query = rest if woke and len(rest) >= 2 else text
        if woke and len(rest) < 2:
            await self.speak(random.choice(["Oi?", "Estou ouvindo.", "Fala."]))
            return
        reply = await self.brain.respond(query, Ctx(source="voice", is_owner=True, conv="main"))
        await self.speak(reply)

    # ---------------------------------------------------- tarefas em segundo plano
    async def _initiative_loop(self) -> None:
        while True:
            await asyncio.sleep(30)
            try:
                if self.thoughts.initiative_due() and not self.busy() and not self.game.current:
                    text = await asyncio.to_thread(self.thoughts.make_initiative)
                    if text:
                        self.memory.add("main", "assistant", persona.load()["name"], text)
                        self.bus.emit("message", role="assistant", text=text, source="initiative", conv="main")
                        await self.speak(text)
            except Exception as e:  # noqa: BLE001
                self.bus.emit("log", level="debug", text=f"iniciativa: {e}")

    async def _main(self) -> None:
        self.loop = asyncio.get_running_loop()

        def _quiet(loop, context):
            # Windows: navegador/celular fecha a conexão na cara do servidor e o asyncio imprime um traceback inofensivo
            exc = context.get("exception")
            if isinstance(exc, (ConnectionResetError, ConnectionAbortedError, BrokenPipeError)):
                return
            loop.default_exception_handler(context)
        self.loop.set_exception_handler(_quiet)
        from . import hardening
        await asyncio.to_thread(hardening.lock_down)
        asyncio.get_running_loop().run_in_executor(None, hardening.verify)
        from .server import serve
        asyncio.create_task(self.game.loop())
        asyncio.create_task(self._initiative_loop())
        asyncio.create_task(self.mcp.start())
        try:
            from . import updater
            updater.run_pending()          # instala dependências pedidas por uma atualização
        except Exception as e:  # noqa: BLE001
            self.bus.emit("log", level="warn", text=f"pós-atualização: {e}")
        try:
            if cfg.get("discord.enabled"):
                await self.discord.start()
            if cfg.get("voice.enabled"):
                self.start_voice()
            if cfg.get("homekit.enabled"):
                threading.Thread(target=self.homekit.start, daemon=True).start()
            if cfg.get("vtuber.enabled"):
                self.vtuber.start(self.loop)
            self.stage.start(self.loop)
            from . import release
            release.start(self)
            from . import telemetry
            await asyncio.to_thread(telemetry.apply_default_invite)
            telemetry.host_boot(self)
            if cfg.get("telemetry.enabled"):
                telemetry.start(self)
        except Exception as e:  # noqa: BLE001
            self.bus.emit("log", level="warn", text=f"inicialização: {e}")
        self.ready.set()
        await serve(self)

    def start_voice(self) -> None:
        from .voice_loop import VoiceLoop
        if self.voice is None:
            self.voice = VoiceLoop(self)
        self.voice.start()

    def stop_voice(self) -> None:
        if self.voice:
            self.voice.stop()

    def run_background(self) -> threading.Thread:
        def target() -> None:
            import traceback
            try:
                asyncio.run(self._main())
            except Exception:  # noqa: BLE001
                traceback.print_exc()
        t = threading.Thread(target=target, daemon=True, name="flora-loop")
        t.start()
        return t

    # --------------------------------------------------------------- estado
    def state(self) -> dict:
        from . import __version__
        from .tools import google_tools
        return {
            "version": __version__,
            "name": persona.load()["name"],
            "owner": cfg.get("owner_name"),
            "engines": cfg.get("engines"),
            "emotion": self.emotion.snapshot(),
            "expression": self.emotion.last_expression,
            "llm_last": self.llm.last,
            "game": self.game.status(),
            "discord": self.discord.status(),
            "mcp": self.mcp.status,
            "memory": self.memory.stats(),
            "google": google_tools.status(),
            "voice": {"enabled": bool(self.voice and self.voice.running), "heard": ""},
            "pending": list(self.tools.pending.values()),
            "uptime": int(time.time() - self.started),
        }
