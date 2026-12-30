from __future__ import annotations

import re
import time

import discord
from discord.ext import commands

from ..config import cfg

PINK = 0xF472B6
VIOLET = 0xA78BFA
GREEN = 0x4ADE80
RED = 0xF87171
GOLD = 0xFACC15


def emb(title: str = "", desc: str = "", color: int = VIOLET, **kw) -> discord.Embed:
    e = discord.Embed(title=title or None, description=desc or None, color=color)
    if kw.get("footer"):
        e.set_footer(text=kw["footer"])
    if kw.get("image"):
        e.set_image(url=kw["image"])
    if kw.get("thumb"):
        e.set_thumbnail(url=kw["thumb"])
    return e


def money(n: int) -> str:
    return f"{cfg.get('bot.currency', '🌸')} {int(n):,}".replace(",", ".")


_DUR = re.compile(r"(\d+)\s*(s|seg|m|min|h|hr|d|dia|dias|w|sem)", re.I)
_MULT = {"s": 1, "seg": 1, "m": 60, "min": 60, "h": 3600, "hr": 3600, "d": 86400, "dia": 86400, "dias": 86400, "w": 604800, "sem": 604800}


def parse_dur(text: str) -> int:
    """'1h30m' -> segundos. 0 se não entendeu."""
    return sum(int(n) * _MULT[u.lower()] for n, u in _DUR.findall(text or ""))


def fmt_dur(sec: float) -> str:
    sec = int(max(0, sec))
    parts = []
    for name, n in (("d", 86400), ("h", 3600), ("min", 60), ("s", 1)):
        if sec >= n:
            parts.append(f"{sec // n}{name}")
            sec %= n
    return " ".join(parts[:2]) or "0s"


def store(ctx_or_bot):
    bot = getattr(ctx_or_bot, "bot", ctx_or_bot)
    return bot.store


class Cog(commands.Cog):
    """Base: guarda o bot, o banco e o acesso ao app da Flora (para usar o cérebro dela)."""
    cat = "geral"

    def __init__(self, bot) -> None:
        self.bot = bot
        self.db = bot.store

    @property
    def flora(self):
        return self.bot.flora

    async def ask_llm(self, prompt: str, system: str = "", max_tokens: int = 300) -> str:
        import asyncio
        msgs = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": prompt}]
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(None, lambda: self.flora.llm.chat(msgs, max_tokens=max_tokens))


def admin_only():
    return commands.check_any(commands.has_guild_permissions(manage_guild=True), commands.is_owner())


async def confirm_owner(ctx) -> bool:
    return await ctx.bot.is_owner(ctx.author)
