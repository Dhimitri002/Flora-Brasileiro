"""Motor de bot do Discord da Flora: comandos de prefixo + barra (/), economia, jogos, gifs, música, moderação e comunidade."""
from __future__ import annotations

import discord
from discord import app_commands
from discord.ext import commands

from ..config import cfg
from .store import Store

COGS = ["economy", "games", "gacha", "music", "mod", "community", "utility", "fun"]   # 'fun' por último (cria comandos dinâmicos)
SLASH_LIMIT = 100


def make_bot(service, intents) -> commands.Bot:
    prefix = cfg.get("bot.prefix", "!") or "!"
    bot = commands.Bot(command_prefix=commands.when_mentioned_or(prefix), intents=intents, help_command=None, case_insensitive=True,
                       allowed_mentions=discord.AllowedMentions(everyone=False, roles=False, users=True))
    bot.store = Store()
    bot.flora = service.app
    bot.service = service
    _orig = bot.is_owner

    async def _is_owner(user):
        return service._is_owner(user.id) or await _orig(user)
    bot.is_owner = _is_owner

    @bot.check
    async def _gate(ctx):
        if not cfg.get("bot.enabled", True):
            return False
        c = ctx.command
        root = c.root_parent or c
        if root.qualified_name in cfg.get("bot.disabled_cmds", []):
            return False
        cat = getattr(ctx.cog, "cat", "")
        if cat in ("economy", "games", "gacha", "music", "moderation", "gifs") and cfg.get(f"bot.{cat}", True) is False:
            return False
        return True

    @bot.event
    async def on_command_error(ctx, err):
        err = getattr(err, "original", err)
        if isinstance(err, (commands.CommandNotFound, commands.CheckFailure)) and not isinstance(err, (commands.MissingPermissions, commands.BotMissingPermissions, commands.NoPrivateMessage)):
            return
        msg = None
        if isinstance(err, commands.MissingPermissions):
            msg = "Você não tem permissão para isso."
        elif isinstance(err, commands.BotMissingPermissions):
            msg = "Eu não tenho permissão para isso aqui. Dê ao meu cargo: " + ", ".join(p.replace("_", " ") for p in err.missing_permissions)
        elif isinstance(err, commands.NoPrivateMessage):
            msg = "Esse comando só funciona em servidores."
        elif isinstance(err, commands.CommandOnCooldown):
            msg = f"Calma! Tente de novo em {int(err.retry_after)}s."
        elif isinstance(err, (commands.MissingRequiredArgument, commands.BadArgument, commands.BadUnionArgument)):
            msg = f"Faltou algo ou não entendi um argumento. Veja o uso em `/ajuda` ({ctx.command.qualified_name if ctx.command else ''})."
        elif isinstance(err, discord.Forbidden):
            msg = "O Discord não me deixou fazer isso (confira as permissões e o meu cargo)."
        else:
            bot.flora.bus.emit("log", level="warn", text=f"comando {getattr(ctx.command, 'name', '?')}: {type(err).__name__}: {err}")
            msg = "Deu um errinho aqui. Tente de novo em instantes."
        try:
            await ctx.send(msg, ephemeral=True) if ctx.interaction else await ctx.send(msg)
        except Exception:  # noqa: BLE001
            pass

    async def _tree_error(it: discord.Interaction, err: app_commands.AppCommandError):
        try:
            await bot.on_command_error(await commands.Context.from_interaction(it), err)
        except Exception:  # noqa: BLE001
            pass
    bot.tree.on_error = _tree_error
    return bot


async def load_all(bot) -> list[str]:
    errors = []
    for name in COGS:
        try:
            await bot.load_extension(f"flora.botengine.{name}")
        except Exception as e:  # noqa: BLE001
            errors.append(f"{name}: {type(e).__name__}: {e}")
    # a Discord aceita no máximo 100 comandos de barra; o que passar disso continua funcionando com o prefixo
    cmds = bot.tree.get_commands()
    if len(cmds) > SLASH_LIMIT:
        for c in cmds[SLASH_LIMIT:]:
            bot.tree.remove_command(c.name, type=c.type)
    return errors


async def sync_slash(bot) -> None:
    if not cfg.get("bot.slash", True):
        return
    for g in bot.guilds:           # por servidor: aparece na hora (o global pode levar até 1h)
        try:
            bot.tree.copy_global_to(guild=g)
            await bot.tree.sync(guild=g)
        except Exception as e:  # noqa: BLE001
            bot.flora.bus.emit("log", level="warn", text=f"slash em {g.name}: {e}")


def stats(bot) -> dict:
    names = {c.qualified_name for c in bot.walk_commands() if not c.hidden}
    return {"commands": len(names), "slash": len(bot.tree.get_commands()), "cogs": sorted(bot.cogs)}
