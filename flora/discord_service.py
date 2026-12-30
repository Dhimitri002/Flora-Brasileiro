"""Discord: responde mensagens/menções, lê e envia mensagens, entra em chamada, ouve e fala.

Precisa de: DISCORD_BOT_TOKEN no .env + intents "Message Content" e "Server Members" no Developer Portal.
Para OUVIR em chamada: pip install discord-ext-voice-recv  (e ffmpeg vem do pacote imageio-ffmpeg).
Client ID/Secret só são necessários para gerar o link de convite OAuth2 (mostrado na interface).
"""
from __future__ import annotations

import asyncio
import io
import os
import secrets
import tempfile
import time
from collections import deque

import numpy as np

from .config import cfg, get_keys
from .engines import persona, wake
from .providers import audio_utils, stt, tts
from .tools.registry import Ctx

try:
    import discord
except ImportError:  # pragma: no cover
    discord = None

try:
    from discord.ext import voice_recv
except Exception:  # noqa: BLE001
    voice_recv = None

PERMS = 274878286912  # ver mensagens, enviar, ler histórico, conectar, falar, usar voz


def invite_url() -> str:
    cid = (get_keys(["DISCORD_CLIENT_ID"]) or [""])[0]
    if not cid:
        return ""
    return f"https://discord.com/oauth2/authorize?client_id={cid}&permissions={PERMS}&scope=bot%20applications.commands"


async def botengine_sync(bot) -> None:
    from . import botengine
    await botengine.sync_slash(bot)


def _chunks(text: str, n: int = 1900):
    for i in range(0, len(text), n):
        yield text[i:i + n]


if voice_recv:
    class _Sink(voice_recv.AudioSink):  # type: ignore[misc]
        def __init__(self, service: "DiscordService") -> None:
            super().__init__()
            self.svc = service

        def wants_opus(self) -> bool:
            return False

        def write(self, user, data) -> None:
            if user is None or getattr(user, "bot", False):
                return
            self.svc.feed_voice(user, data.pcm)

        def cleanup(self) -> None:
            pass


class DiscordService:
    def __init__(self, app) -> None:
        self.app = app
        self.client = None
        self.task: asyncio.Task | None = None
        self.ready = False
        self.error = ""
        self.inbox: deque = deque(maxlen=60)          # menções/mensagens que chamaram a Flora
        self.vc = None
        self.speaking = False
        self._buf: dict[int, bytearray] = {}
        self._last: dict[int, float] = {}
        self._users: dict[int, object] = {}
        self._active_until: dict[int, float] = {}
        self._mon: asyncio.Task | None = None
        self.pair_code = secrets.token_hex(3).upper()        # o dono manda "!dono CODIGO" na DM para se cadastrar
        self._rate: dict[int, deque] = {}
        self._say_gen = 0

    # -------------------------------------------------------------- ciclo
    def status(self) -> dict:
        return {"enabled": bool(cfg.get("discord.enabled")), "ready": self.ready, "error": self.error,
                "user": str(self.client.user) if self.client and self.client.user else "",
                "guilds": [g.name for g in self.client.guilds] if self.client and self.ready else [],
                "voice": self.vc.channel.name if self.vc and self.vc.is_connected() else "",
                "can_listen": bool(voice_recv), "invite": invite_url(), "has_token": bool(get_keys(["DISCORD_BOT_TOKEN"])),
                "pair_code": self.pair_code, "owner_ids": [str(x) for x in cfg.get("discord.owner_ids", [])],
                "latency_ms": int(self.client.latency * 1000) if self.client and self.ready and self.client.latency == self.client.latency else None,
                "members_in_voice": [m.display_name for m in self.vc.channel.members] if self.vc and self.vc.is_connected() else []}

    async def start(self) -> None:
        if discord is None:
            self.error = "discord.py não instalado"
            return
        token = (get_keys(["DISCORD_BOT_TOKEN"]) or [""])[0]
        if not token:
            self.error = "sem DISCORD_BOT_TOKEN"
            return
        await self.stop()
        intents = discord.Intents.default()
        intents.message_content = True
        intents.members = True
        intents.voice_states = True
        from . import botengine
        from discord.ext import commands as _cmds   # noqa: F401
        self.client = botengine.make_bot(self, intents)
        self.client.service = self
        self.error = ""
        self.bot_errors = await botengine.load_all(self.client) if cfg.get("bot.enabled", True) else []
        for e in self.bot_errors:
            self.app.bus.emit("log", level="warn", text=f"bot discord: {e}")

        @self.client.event
        async def on_ready():
            self.ready = True
            self.error = ""
            if cfg.get("bot.enabled", True):
                asyncio.create_task(botengine_sync(self.client))
            try:
                await self.client.change_presence(activity=discord.Game(cfg.get("discord.status_text", "conversando com você")))
            except Exception:  # noqa: BLE001
                pass
            self.app.bus.emit("discord", status=self.status())

        @self.client.event
        async def on_voice_state_update(member, before, after):
            await self._on_voice_state(member, before, after)

        @self.client.event
        async def on_message(m):
            if m.author.bot:
                return
            if cfg.get("bot.enabled", True):
                ctx = await self.client.get_context(m)
                if ctx.valid:
                    await self.client.invoke(ctx)
                    return
                await self._grant_xp(m)
            await self._on_message(m)

        @self.client.event
        async def on_guild_join(g):
            if cfg.get("bot.enabled", True):
                await botengine_sync(self.client)

        async def runner():
            try:
                await self.client.start(token)
            except Exception as e:  # noqa: BLE001
                self.error = f"{type(e).__name__}: {str(e)[:150]}"
                self.ready = False
                self.app.bus.emit("discord", status=self.status())

        self.task = asyncio.create_task(runner())
        self._mon = asyncio.create_task(self._voice_monitor())

    async def stop(self) -> None:
        self.ready = False
        for t in (self._mon,):
            if t:
                t.cancel()
        try:
            if self.vc and self.vc.is_connected():
                await self.vc.disconnect()
        except Exception:  # noqa: BLE001
            pass
        self.vc = None
        if self.client:
            try:
                await self.client.close()
            except Exception:  # noqa: BLE001
                pass
        if self.task:
            self.task.cancel()
        self.client = None

    async def _grant_xp(self, m) -> None:
        if not m.guild or not cfg.get("bot.xp", True) or len(m.content) < 4:
            return
        try:
            lvl, up = self.client.store.add_xp(m.guild.id, m.author.id, __import__("random").randint(8, 16), cfg.get("bot.xp_cooldown_s", 45))
            if up:
                self.client.store.add_bal(m.author.id, lvl * 20)
                await m.channel.send(f"⭐ {m.author.mention} subiu para o **nível {lvl}**! (+{lvl * 20} {cfg.get('bot.currency', '🌸')})", delete_after=20)
        except Exception as e:  # noqa: BLE001
            self.app.bus.emit("log", level="debug", text=f"xp: {e}")

    # ----------------------------------------------------------- mensagens
    def is_flora_owner(self, uid: int) -> bool:
        return self._is_owner(uid)

    def _is_owner(self, uid: int) -> bool:
        return uid in [int(x) for x in cfg.get("discord.owner_ids", []) if str(x).isdigit()]

    def _rate_ok(self, uid: int) -> bool:
        """Anti-spam: no máximo N respostas por minuto para cada pessoa (o dono não tem limite)."""
        dq = self._rate.setdefault(uid, deque(maxlen=20))
        now = time.time()
        while dq and now - dq[0] > 60:
            dq.popleft()
        if len(dq) >= cfg.get("discord.max_per_minute", 6):
            return False
        dq.append(now)
        return True

    async def _on_message(self, m) -> None:
        if m.author.bot or not self.client or m.author.id == self.client.user.id:
            return
        text = m.content or ""
        is_dm = m.guild is None
        owner = self._is_owner(m.author.id)
        # pareamento: na DM, "!dono CODIGO" cadastra quem escreveu como dono
        if is_dm and text.strip().lower().startswith(("!dono", "!owner")):
            code = text.split(None, 1)[1].strip().upper() if len(text.split(None, 1)) > 1 else ""
            if code == self.pair_code:
                ids = [str(x) for x in cfg.get("discord.owner_ids", [])]
                if str(m.author.id) not in ids:
                    ids.append(str(m.author.id))
                    cfg.set("discord.owner_ids", ids)
                self.pair_code = secrets.token_hex(3).upper()
                await m.channel.send("Pronto, agora eu sei que você é o meu dono.")
                self.app.bus.emit("discord", status=self.status())
            else:
                await m.channel.send("Código incorreto. Veja o código atual na página Discord da Flora.")
            return
        mentioned = self.client.user in m.mentions
        woke, rest = wake.detect(text) if text else (False, text)
        named = woke and cfg.get("discord.reply_to_name")
        free = (not is_dm) and str(m.channel.id) in [str(c) for c in cfg.get("discord.free_channels", [])]
        called = mentioned or named
        if called or is_dm:
            self.inbox.append({"id": m.id, "channel": m.channel.id, "author": m.author.display_name,
                               "text": text[:300], "guild": m.guild.name if m.guild else "DM", "ts": time.time()})
            self.app.bus.emit("discord_msg", author=m.author.display_name, text=text[:200])
        allowed = cfg.get("discord.allowed_channels", [])
        if allowed and not is_dm and str(m.channel.id) not in [str(a) for a in allowed]:
            return
        if is_dm:
            if not (cfg.get("discord.reply_in_dm") and (owner or cfg.get("discord.dm_strangers", False))):
                return
        elif not ((mentioned and cfg.get("discord.reply_to_mentions")) or named or free):
            return
        if not owner and not self._rate_ok(m.author.id):
            return
        clean = text.replace(f"<@{self.client.user.id}>", "").replace(f"<@!{self.client.user.id}>", "").strip()
        if named and rest:
            clean = rest
        for u in m.mentions:      # <@123> vira @nome para o modelo entender
            clean = clean.replace(f"<@{u.id}>", f"@{u.display_name}").replace(f"<@!{u.id}>", f"@{u.display_name}")
        clean = clean or "oi"
        if m.attachments:
            clean += " [anexo: " + ", ".join(a.filename for a in m.attachments[:3]) + "]"
        where = f"servidor '{m.guild.name}', canal #{m.channel.name}" if m.guild else "mensagem privada"
        ctx = Ctx(source="discord", is_owner=owner, conv=f"discord:{m.channel.id}", extra={"where": where, "author": m.author.display_name, "discord_id": str(m.author.id)})
        try:
            await m.add_reaction("👀")
        except Exception:  # noqa: BLE001
            pass
        async with m.channel.typing():
            try:
                reply = await asyncio.wait_for(self.app.brain.respond(clean, ctx, who=m.author.display_name), 90)
            except asyncio.TimeoutError:
                reply = "Demorei demais para pensar. Pode repetir?"
            except Exception as e:  # noqa: BLE001
                self.app.bus.emit("log", level="warn", text=f"discord: {e}")
                reply = "Tive um problema aqui para responder. Tenta de novo em instantes."
        try:
            await m.remove_reaction("👀", self.client.user)
        except Exception:  # noqa: BLE001
            pass
        first = True
        for part in _chunks(reply):
            try:
                await (m.reply(part, mention_author=False) if first else m.channel.send(part))
            except Exception:  # noqa: BLE001
                await m.channel.send(part)
            first = False

    async def _on_voice_state(self, member, before, after) -> None:
        """Entra sozinha na call do dono (se auto_join_voice) e sai quando fica vazia."""
        if not self.ready or member.bot:
            return
        try:
            if cfg.get("discord.auto_join_voice") and self._is_owner(member.id) and after.channel and not (self.vc and self.vc.is_connected()):
                if isinstance(after.channel, discord.VoiceChannel):
                    await self.join(str(after.channel.id))
            if self.vc and self.vc.is_connected() and before.channel == self.vc.channel and len(
                    [x for x in self.vc.channel.members if not x.bot]) == 0:
                await self.leave()
        except Exception as e:  # noqa: BLE001
            self.app.bus.emit("log", level="warn", text=f"voz discord: {e}")

    # ---------------------------------------------------------------- envio
    def _find_channel(self, ref: str):
        ref = str(ref).strip().lstrip("#")
        if ref.isdigit():
            ch = self.client.get_channel(int(ref))
            if ch:
                return ch
        for g in self.client.guilds:
            for ch in g.channels:
                if ch.name.lower() == ref.lower():
                    return ch
        return None

    async def send(self, target: str, text: str) -> str:
        if not self.ready:
            return "Discord não está conectado."
        ch = self._find_channel(target)
        if ch is None and str(target).isdigit():
            try:
                user = await self.client.fetch_user(int(target))
                ch = await user.create_dm()
            except Exception as e:  # noqa: BLE001
                return f"Não achei o destino: {e}"
        if ch is None:
            return f"Não achei '{target}'. Use discord_list para ver canais."
        for part in _chunks(text):
            await ch.send(part)
        return f"Enviei para {getattr(ch, 'name', 'DM')}."

    async def read(self, channel: str, limit: int = 10) -> str:
        ch = self._find_channel(channel)
        if ch is None or not hasattr(ch, "history"):
            return "Canal não encontrado."
        msgs = [m async for m in ch.history(limit=int(limit))]
        return "\n".join(f"{m.author.display_name}: {m.content[:200]}" for m in reversed(msgs)) or "(vazio)"

    def channels(self) -> list[dict]:
        if not self.ready:
            return []
        out = []
        for g in self.client.guilds:
            out.append({"guild": g.name, "id": str(g.id),
                        "text": [{"id": str(c.id), "name": c.name} for c in g.text_channels],
                        "voice": [{"id": str(c.id), "name": c.name, "members": len(c.members)} for c in g.voice_channels]})
        return out

    async def send_text(self, channel: str, text: str) -> str:
        return await self.send(channel, text)

    def mentions(self, limit: int = 10) -> str:
        items = list(self.inbox)[-int(limit):]
        if not items:
            return "Ninguém me chamou recentemente."
        return "\n".join(f"[{i['guild']}] {i['author']}: {i['text']} (canal {i['channel']})" for i in items)

    def list_all(self) -> str:
        if not self.ready:
            return "Discord não está conectado."
        out = []
        for g in self.client.guilds:
            chans = ", ".join(f"#{c.name}({c.id})" for c in g.text_channels[:15])
            vcs = ", ".join(f"🔊{c.name}({c.id})" for c in g.voice_channels[:10])
            out.append(f"{g.name}: {chans} | {vcs}")
        return "\n".join(out)

    # ------------------------------------------------------------------ voz
    async def join(self, channel: str = "") -> str:
        if not self.ready:
            return "Discord não está conectado."
        target = self._find_channel(channel) if channel else None
        if target is None:
            for g in self.client.guilds:
                for vc in g.voice_channels:
                    if any(self._is_owner(mb.id) for mb in vc.members):
                        target = vc
                        break
                if target:
                    break
        if target is None or not hasattr(target, "members") or not isinstance(target, discord.VoiceChannel):
            return "Não achei o canal de voz (diga o nome/ID ou entre em um canal e me peça de novo)."
        if self.vc and self.vc.is_connected():
            await self.vc.disconnect()
        cls = voice_recv.VoiceRecvClient if voice_recv else discord.VoiceClient
        self.vc = await target.connect(cls=cls)
        if voice_recv and cfg.get("discord.voice_listen"):
            self.vc.listen(_Sink(self))
            return f"Entrei em '{target.name}' e estou ouvindo."
        return f"Entrei em '{target.name}' (só falando: instale discord-ext-voice-recv para ouvir)."

    async def leave(self) -> str:
        if self.vc and self.vc.is_connected():
            await self.vc.disconnect()
            self.vc = None
            return "Saí da chamada."
        return "Não estou em nenhuma chamada."

    def feed_voice(self, user, pcm: bytes) -> None:   # chamada em outra thread
        uid = user.id
        self._buf.setdefault(uid, bytearray()).extend(pcm)
        self._last[uid] = time.time()
        self._users[uid] = user

    async def _voice_monitor(self) -> None:
        while True:
            await asyncio.sleep(0.3)
            now = time.time()
            for uid in list(self._buf):
                b = self._buf[uid]
                if b and now - self._last.get(uid, now) > 0.9:
                    data, self._buf[uid] = bytes(b), bytearray()
                    if len(data) > 48000 * 4 * 0.5 and not self.speaking:   # >0,5 s
                        asyncio.create_task(self._handle_utterance(self._users[uid], data))
                elif len(b) > 48000 * 4 * 25:     # corta falas gigantes
                    self._buf[uid] = bytearray()

    async def _handle_utterance(self, user, pcm48: bytes) -> None:
        a = np.frombuffer(pcm48, dtype=np.int16).reshape(-1, 2).astype(np.float32).mean(axis=1)
        n = len(a) // 3 * 3
        a16 = a[:n].reshape(-1, 3).mean(axis=1).astype(np.int16)           # 48k -> 16k
        if np.sqrt(np.mean(a16.astype(np.float32) ** 2)) < 250:
            return
        try:
            text = await asyncio.to_thread(stt.transcribe, audio_utils.pcm_to_wav(a16.tobytes()))
        except Exception as e:  # noqa: BLE001
            self.app.bus.emit("log", level="warn", text=f"STT discord: {e}")
            return
        if not text or len(text) < 2:
            return
        now = time.time()
        woke, rest = wake.detect(text)
        if cfg.get("discord.voice_wake_required", True) and not woke and now > self._active_until.get(user.id, 0):
            return
        if woke and len(rest) >= 2:
            text = rest
        self._active_until[user.id] = now + cfg.get("voice.conversation_window_s", 25)
        ctx = Ctx(source="voice", is_owner=self._is_owner(user.id), conv="discord:voice")
        reply = await self.app.brain.respond(text, ctx, who=user.display_name)
        await self.say(reply)

    async def say(self, text: str) -> None:
        """Fala na chamada frase por frase (a 1ª sai rápido; as outras sintetizam enquanto toca)."""
        if not (self.vc and self.vc.is_connected()):
            return
        self._say_gen += 1
        gen = self._say_gen
        sentences = tts.split_sentences(text) or ["Pronto."]
        expr = self.app.emotion.expression()
        self.speaking = True
        music = getattr(self.client, "music", None)
        resume = music.suspend(self.vc.guild.id) if music else None
        try:
            tasks = [asyncio.ensure_future(tts.synthesize(s_, expr)) for s_ in sentences[:2]]
            nxt = 2
            for i in range(len(sentences)):
                data, mime = await tasks[i]
                if nxt < len(sentences):
                    tasks.append(asyncio.ensure_future(tts.synthesize(sentences[nxt], expr)))
                    nxt += 1
                if gen != self._say_gen or not (self.vc and self.vc.is_connected()):
                    break
                suffix = ".mp3" if "mpeg" in mime else ".wav"
                fd, path = tempfile.mkstemp(suffix=suffix)
                os.close(fd)
                with open(path, "wb") as f:
                    f.write(data)
                try:
                    done = asyncio.Event()
                    loop = asyncio.get_running_loop()
                    src = discord.FFmpegPCMAudio(path, executable=audio_utils.ffmpeg_exe())
                    self.vc.play(src, after=lambda _e: loop.call_soon_threadsafe(done.set))
                    await asyncio.wait_for(done.wait(), 120)
                finally:
                    try:
                        os.remove(path)
                    except OSError:
                        pass
        finally:
            self.speaking = False
            if resume:
                resume()

