"""Música e rádio lofi na call (YouTube via yt-dlp). Divide a conexão de voz com a Flora: quando ela fala, a música dá uma pausa."""
from __future__ import annotations

import asyncio
from collections import deque
from dataclasses import dataclass

import discord
from discord.ext import commands

from ..providers import audio_utils
from .common import PINK, Cog, emb

STATIONS = {
    "lofi": ("https://www.youtube.com/watch?v=jfKfPfyJRdk", "lofi hip hop radio 📚"),
    "synthwave": ("https://www.youtube.com/watch?v=4xDzrJKXOOY", "synthwave radio 🌆"),
}
FFMPEG_OPTS = {"before_options": "-reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5", "options": "-vn"}


@dataclass
class Track:
    title: str
    page: str
    stream: str
    who: str
    live: bool = False


class GuildPlayer:
    def __init__(self) -> None:
        self.queue: deque[Track] = deque()
        self.cur: Track | None = None
        self.loop = False
        self.volume = 0.5
        self.suspended = False


def _extract(query: str) -> Track:
    import yt_dlp
    opts = {"format": "bestaudio/best", "quiet": True, "noplaylist": True, "default_search": "ytsearch1", "skip_download": True}
    with yt_dlp.YoutubeDL(opts) as y:
        info = y.extract_info(query, download=False)
        if "entries" in info:
            info = info["entries"][0]
    return Track(info.get("title", "?"), info.get("webpage_url", query), info["url"], "", bool(info.get("is_live")))


class Music(Cog):
    cat = "music"

    def __init__(self, bot) -> None:
        super().__init__(bot)
        self.players: dict[int, GuildPlayer] = {}
        bot.music = self

    def P(self, gid: int) -> GuildPlayer:
        return self.players.setdefault(gid, GuildPlayer())

    # --------------------------------------------------------------- conexão
    async def _vc(self, ctx):
        if not ctx.author.voice or not ctx.author.voice.channel:
            await ctx.send("Entre em um canal de voz primeiro.")
            return None
        vc = ctx.guild.voice_client
        if vc and vc.is_connected():
            if vc.channel != ctx.author.voice.channel:
                await vc.move_to(ctx.author.voice.channel)
            return vc
        svc = getattr(self.bot, "service", None)
        if svc is not None:
            await svc.join(str(ctx.author.voice.channel.id))
            svc_vc = svc.vc
            if svc_vc and svc_vc.is_connected():
                return svc_vc
        try:
            return await ctx.author.voice.channel.connect()
        except Exception as e:  # noqa: BLE001
            await ctx.send(f"Não consegui entrar na call: {e}. (Falta o PyNaCl? Rode o instalador de novo.)")
            return None

    def _play_next(self, gid: int, vc) -> None:
        p = self.P(gid)
        if p.suspended:
            return
        if p.cur and p.loop:
            p.queue.appendleft(p.cur)
        if not p.queue:
            p.cur = None
            return
        t = p.queue.popleft()
        p.cur = t
        try:
            src = discord.PCMVolumeTransformer(discord.FFmpegPCMAudio(t.stream, executable=audio_utils.ffmpeg_exe(), **FFMPEG_OPTS), volume=p.volume)
            vc.play(src, after=lambda e: self.bot.loop.call_soon_threadsafe(self._play_next, gid, vc))
        except Exception as e:  # noqa: BLE001
            self.bot.flora.bus.emit("log", level="warn", text=f"música: {e}")
            p.cur = None
            self.bot.loop.call_soon_threadsafe(self._play_next, gid, vc)

    # chamado pela Flora quando ela vai falar na call
    def suspend(self, gid: int):
        p = self.players.get(gid)
        svc = getattr(self.bot, "service", None)
        vc = svc.vc if svc else None
        if not p or not p.cur or not vc or not (vc.is_playing() or vc.is_paused()):
            return None
        p.suspended = True
        p.queue.appendleft(p.cur)       # recomeça a faixa depois (rádios ao vivo continuam ao vivo)
        p.cur = None
        vc.stop()

        def resume():
            p.suspended = False
            if not vc.is_playing():
                self._play_next(gid, vc)
        return resume

    async def _enqueue(self, ctx, query: str):
        try:
            import yt_dlp  # noqa: F401
        except ImportError:
            return await ctx.send("Falta o yt-dlp. Rode o instalador de novo ou `pip install yt-dlp`.")
        vc = await self._vc(ctx)
        if not vc:
            return
        loop = asyncio.get_running_loop()
        try:
            t = await loop.run_in_executor(None, _extract, query)
        except Exception as e:  # noqa: BLE001
            return await ctx.send(f"Não consegui carregar isso: {str(e)[:150]}")
        t.who = ctx.author.display_name
        p = self.P(ctx.guild.id)
        p.queue.append(t)
        started = not (vc.is_playing() or vc.is_paused())
        if started:
            self._play_next(ctx.guild.id, vc)
        await ctx.send(embed=emb("🎶 Tocando agora" if started else "➕ Adicionada à fila", f"**{t.title}**" + (" (ao vivo)" if t.live else ""), PINK))

    # --------------------------------------------------------------- comandos
    @commands.hybrid_command(name="tocar", aliases=["play", "p"], description="Toca uma música (nome ou link do YouTube)")
    @commands.guild_only()
    async def tocar(self, ctx, *, busca: str):
        if ctx.interaction:
            await ctx.defer()
        await self._enqueue(ctx, busca)

    @commands.hybrid_command(name="lofi", aliases=["radio", "rádio"], description="Liga uma rádio 24h: lofi ou synthwave")
    @commands.guild_only()
    async def lofi(self, ctx, estacao: str = "lofi"):
        if ctx.interaction:
            await ctx.defer()
        url, nome = STATIONS.get(estacao.lower(), STATIONS["lofi"])
        await ctx.send(f"Ligando a rádio **{nome}**…")
        await self._enqueue(ctx, url)

    @commands.hybrid_command(name="pular", aliases=["skip", "next"], description="Pula a música atual")
    @commands.guild_only()
    async def pular(self, ctx):
        vc = ctx.guild.voice_client or getattr(getattr(self.bot, "service", None), "vc", None)
        if vc and (vc.is_playing() or vc.is_paused()):
            self.P(ctx.guild.id).loop = False
            vc.stop()
            return await ctx.send("⏭️ Pulei.")
        await ctx.send("Não tem nada tocando.")

    @commands.hybrid_command(name="parar", aliases=["stop"], description="Para a música e limpa a fila")
    @commands.guild_only()
    async def parar(self, ctx):
        p = self.P(ctx.guild.id)
        p.queue.clear()
        p.cur, p.loop = None, False
        vc = ctx.guild.voice_client or getattr(getattr(self.bot, "service", None), "vc", None)
        if vc and (vc.is_playing() or vc.is_paused()):
            vc.stop()
        await ctx.send("⏹️ Parei e limpei a fila.")

    @commands.hybrid_command(name="pausar", aliases=["pause"], description="Pausa ou continua a música")
    @commands.guild_only()
    async def pausar(self, ctx):
        vc = ctx.guild.voice_client
        if not vc:
            return await ctx.send("Não estou tocando.")
        if vc.is_paused():
            vc.resume()
            return await ctx.send("▶️ Continuando.")
        vc.pause()
        await ctx.send("⏸️ Pausado.")

    @commands.hybrid_command(name="fila", aliases=["queue", "q"], description="Mostra a fila de músicas")
    @commands.guild_only()
    async def fila(self, ctx):
        p = self.P(ctx.guild.id)
        lines = ([f"▶️ **{p.cur.title}**"] if p.cur else []) + [f"{i}. {t.title}" for i, t in enumerate(list(p.queue)[:15], 1)]
        await ctx.send(embed=emb("🎵 Fila", "\n".join(lines) or "Vazia.", PINK))

    @commands.hybrid_command(name="volume", aliases=["vol"], description="Volume da música (1 a 100)")
    @commands.guild_only()
    async def volume(self, ctx, valor: int):
        p = self.P(ctx.guild.id)
        p.volume = max(1, min(100, valor)) / 100
        vc = ctx.guild.voice_client
        if vc and vc.source and hasattr(vc.source, "volume"):
            vc.source.volume = p.volume
        await ctx.send(f"🔊 Volume em {int(p.volume * 100)}%.")

    @commands.hybrid_command(with_app_command=False, name="repetir", aliases=["loop"], description="Liga/desliga repetir a música atual")
    @commands.guild_only()
    async def repetir(self, ctx):
        p = self.P(ctx.guild.id)
        p.loop = not p.loop
        await ctx.send("🔁 Repetição " + ("ligada." if p.loop else "desligada."))

    @commands.hybrid_command(name="tocando", aliases=["np", "nowplaying"], description="O que está tocando")
    @commands.guild_only()
    async def tocando(self, ctx):
        p = self.P(ctx.guild.id)
        if not p.cur:
            return await ctx.send("Nada tocando.")
        await ctx.send(embed=emb("🎶 Tocando agora", f"[{p.cur.title}]({p.cur.page})\nPedido por {p.cur.who}", PINK))

    @commands.hybrid_command(name="sair", aliases=["leave", "disconnect", "dc"], description="Sai da call")
    @commands.guild_only()
    async def sair(self, ctx):
        self.P(ctx.guild.id).queue.clear()
        svc = getattr(self.bot, "service", None)
        if svc and svc.vc and svc.vc.guild.id == ctx.guild.id:
            await svc.leave()
        elif ctx.guild.voice_client:
            await ctx.guild.voice_client.disconnect()
        await ctx.send("👋 Saí da call.")


async def setup(bot):
    await bot.add_cog(Music(bot))
