"""Moderação (estilo Carl-bot/Dyno): kick, ban, mute, limpar, avisos, slowmode, lock, automod e registro de ações."""
from __future__ import annotations

import datetime as dt
import re
import time
from collections import defaultdict, deque

import discord
from discord.ext import commands

from .common import GREEN, PINK, RED, Cog, emb, fmt_dur, parse_dur

INVITE = re.compile(r"(discord\.gg|discord(app)?\.com/invite)/\w+", re.I)
LINK = re.compile(r"https?://\S+", re.I)
BAD = ["porra", "caralho", "fdp", "puta que", "arrombado", "vsf", "vai se fuder"]    # lista pequena padrão (cada servidor pode trocar)


def can_act(ctx, target: discord.Member) -> str:
    if target.id == ctx.author.id:
        return "Você não pode fazer isso consigo mesmo."
    if target.id == ctx.guild.owner_id:
        return "Não dá para fazer isso com o dono do servidor."
    if target.top_role >= ctx.guild.me.top_role:
        return "O cargo dessa pessoa está acima (ou igual) ao meu. Suba o meu cargo nas configurações."
    if ctx.author.id != ctx.guild.owner_id and target.top_role >= ctx.author.top_role:
        return "O cargo dessa pessoa é maior ou igual ao seu."
    return ""


class Moderation(Cog):
    cat = "moderation"

    def __init__(self, bot) -> None:
        super().__init__(bot)
        self.spam: dict[tuple, deque] = defaultdict(lambda: deque(maxlen=8))

    async def log(self, guild: discord.Guild, text: str, color: int = PINK, title: str = "Registro") -> None:
        cid = self.db.cget(guild.id, "log_channel")
        ch = guild.get_channel(cid) if cid else None
        if ch:
            try:
                await ch.send(embed=emb(title, text, color))
            except Exception:  # noqa: BLE001
                pass

    # ------------------------------------------------------------- punições
    @commands.hybrid_command(name="expulsar", aliases=["kick"], description="Expulsa um membro")
    @commands.guild_only()
    @commands.has_permissions(kick_members=True)
    @commands.bot_has_permissions(kick_members=True)
    async def expulsar(self, ctx, membro: discord.Member, *, motivo: str = "sem motivo"):
        err = can_act(ctx, membro)
        if err:
            return await ctx.send(err)
        await membro.kick(reason=f"{ctx.author}: {motivo}")
        await ctx.send(f"👢 **{membro}** foi expulso. Motivo: {motivo}")
        await self.log(ctx.guild, f"{membro} expulso por {ctx.author}\nMotivo: {motivo}", RED, "Expulsão")

    @commands.hybrid_command(name="banir", aliases=["ban"], description="Bane um membro")
    @commands.guild_only()
    @commands.has_permissions(ban_members=True)
    @commands.bot_has_permissions(ban_members=True)
    async def banir(self, ctx, membro: discord.Member, *, motivo: str = "sem motivo"):
        err = can_act(ctx, membro)
        if err:
            return await ctx.send(err)
        await membro.ban(reason=f"{ctx.author}: {motivo}", delete_message_days=0)
        await ctx.send(f"🔨 **{membro}** foi banido. Motivo: {motivo}")
        await self.log(ctx.guild, f"{membro} banido por {ctx.author}\nMotivo: {motivo}", RED, "Banimento")

    @commands.hybrid_command(name="desbanir", aliases=["unban"], description="Desbane pelo ID do usuário")
    @commands.guild_only()
    @commands.has_permissions(ban_members=True)
    @commands.bot_has_permissions(ban_members=True)
    async def desbanir(self, ctx, id_usuario: str):
        if not id_usuario.isdigit():
            return await ctx.send("Passe o ID numérico do usuário.")
        try:
            await ctx.guild.unban(discord.Object(int(id_usuario)))
        except discord.NotFound:
            return await ctx.send("Essa pessoa não está banida.")
        await ctx.send("✅ Desbanido.")

    @commands.hybrid_command(name="mutar", aliases=["mute", "timeout", "castigo"], description="Deixa de castigo (timeout). Ex.: 10m, 2h")
    @commands.guild_only()
    @commands.has_permissions(moderate_members=True)
    @commands.bot_has_permissions(moderate_members=True)
    async def mutar(self, ctx, membro: discord.Member, duracao: str = "10m", *, motivo: str = "sem motivo"):
        err = can_act(ctx, membro)
        if err:
            return await ctx.send(err)
        s = parse_dur(duracao)
        if s <= 0 or s > 28 * 86400:
            return await ctx.send("Duração inválida (de 1s até 28d). Ex.: 30m, 2h, 1d.")
        await membro.timeout(dt.timedelta(seconds=s), reason=f"{ctx.author}: {motivo}")
        await ctx.send(f"🔇 **{membro.display_name}** de castigo por {fmt_dur(s)}. Motivo: {motivo}")
        await self.log(ctx.guild, f"{membro} mutado por {ctx.author} ({fmt_dur(s)})\nMotivo: {motivo}", RED, "Mute")

    @commands.hybrid_command(name="desmutar", aliases=["unmute"], description="Tira o castigo")
    @commands.guild_only()
    @commands.has_permissions(moderate_members=True)
    @commands.bot_has_permissions(moderate_members=True)
    async def desmutar(self, ctx, membro: discord.Member):
        await membro.timeout(None)
        await ctx.send(f"🔊 {membro.display_name} voltou a falar.")

    @commands.hybrid_command(name="limpar", aliases=["clear", "purge"], description="Apaga mensagens recentes (até 200)")
    @commands.guild_only()
    @commands.has_permissions(manage_messages=True)
    @commands.bot_has_permissions(manage_messages=True)
    async def limpar(self, ctx, quantidade: int, membro: discord.Member = None):
        n = max(1, min(200, quantidade))
        if ctx.interaction:
            await ctx.defer(ephemeral=True)
        deleted = await ctx.channel.purge(limit=n + (0 if ctx.interaction else 1), check=(lambda m: m.author == membro) if membro else None)
        await ctx.send(f"🧹 Apaguei {len(deleted) - (0 if ctx.interaction else 1)} mensagens.", delete_after=5)

    @commands.hybrid_command(name="avisar", aliases=["warn"], description="Dá um aviso a um membro")
    @commands.guild_only()
    @commands.has_permissions(manage_messages=True)
    async def avisar(self, ctx, membro: discord.Member, *, motivo: str = "sem motivo"):
        err = can_act(ctx, membro)
        if err:
            return await ctx.send(err)
        self.db.q("INSERT INTO warns(guild,user,mod,reason,ts) VALUES(?,?,?,?,?)", (ctx.guild.id, membro.id, ctx.author.id, motivo[:200], time.time()))
        n = self.db.one("SELECT COUNT(*) c FROM warns WHERE guild=? AND user=?", (ctx.guild.id, membro.id))["c"]
        await ctx.send(f"⚠️ {membro.mention} recebeu um aviso ({n}). Motivo: {motivo}")
        limit = self.db.cget(ctx.guild.id, "warn_limit", 0)
        if limit and n >= limit:
            try:
                await membro.timeout(dt.timedelta(hours=1), reason="limite de avisos")
                await ctx.send(f"{membro.display_name} atingiu {limit} avisos e ficou 1h de castigo.")
            except Exception:  # noqa: BLE001
                pass
        await self.log(ctx.guild, f"{membro} avisado por {ctx.author}\nMotivo: {motivo}", RED, "Aviso")

    @commands.hybrid_command(name="avisos", aliases=["warnings", "warns"], description="Lista os avisos de alguém")
    @commands.guild_only()
    @commands.has_permissions(manage_messages=True)
    async def avisos(self, ctx, membro: discord.Member):
        rows = self.db.all("SELECT * FROM warns WHERE guild=? AND user=? ORDER BY ts DESC LIMIT 15", (ctx.guild.id, membro.id))
        txt = "\n".join(f"`{r['id']}` <t:{int(r['ts'])}:d> — {r['reason']}" for r in rows) or "Nenhum aviso."
        await ctx.send(embed=emb(f"Avisos de {membro.display_name}", txt, RED))

    @commands.hybrid_command(with_app_command=False, name="limparavisos", aliases=["clearwarns"], description="Apaga os avisos de alguém")
    @commands.guild_only()
    @commands.has_permissions(manage_guild=True)
    async def limparavisos(self, ctx, membro: discord.Member):
        self.db.q("DELETE FROM warns WHERE guild=? AND user=?", (ctx.guild.id, membro.id))
        await ctx.send("Avisos apagados.")

    @commands.hybrid_command(with_app_command=False, name="limiteavisos", description="Define quantos avisos dão 1h de castigo automático (0 desliga)")
    @commands.guild_only()
    @commands.has_permissions(manage_guild=True)
    async def limiteavisos(self, ctx, quantidade: int):
        self.db.cset(ctx.guild.id, "warn_limit", max(0, quantidade))
        await ctx.send(f"Limite: {max(0, quantidade) or 'desligado'}.")

    # ---------------------------------------------------------------- canal
    @commands.hybrid_command(name="slowmode", aliases=["modolento"], description="Modo lento do canal em segundos (0 desliga)")
    @commands.guild_only()
    @commands.has_permissions(manage_channels=True)
    @commands.bot_has_permissions(manage_channels=True)
    async def slowmode(self, ctx, segundos: int):
        await ctx.channel.edit(slowmode_delay=max(0, min(21600, segundos)))
        await ctx.send(f"🐢 Modo lento: {max(0, min(21600, segundos))}s.")

    @commands.hybrid_command(name="trancar", aliases=["lock"], description="Impede todo mundo de falar neste canal")
    @commands.guild_only()
    @commands.has_permissions(manage_channels=True)
    @commands.bot_has_permissions(manage_channels=True)
    async def trancar(self, ctx):
        ow = ctx.channel.overwrites_for(ctx.guild.default_role)
        ow.send_messages = False
        await ctx.channel.set_permissions(ctx.guild.default_role, overwrite=ow)
        await ctx.send("🔒 Canal trancado.")

    @commands.hybrid_command(name="destrancar", aliases=["unlock"], description="Libera o canal")
    @commands.guild_only()
    @commands.has_permissions(manage_channels=True)
    @commands.bot_has_permissions(manage_channels=True)
    async def destrancar(self, ctx):
        ow = ctx.channel.overwrites_for(ctx.guild.default_role)
        ow.send_messages = None
        await ctx.channel.set_permissions(ctx.guild.default_role, overwrite=ow)
        await ctx.send("🔓 Canal liberado.")

    @commands.hybrid_command(name="apelido", aliases=["nick"], description="Muda o apelido de alguém")
    @commands.guild_only()
    @commands.has_permissions(manage_nicknames=True)
    @commands.bot_has_permissions(manage_nicknames=True)
    async def apelido(self, ctx, membro: discord.Member, *, novo: str = ""):
        err = can_act(ctx, membro) if membro.id != ctx.author.id else ""
        if err:
            return await ctx.send(err)
        await membro.edit(nick=novo[:32] or None)
        await ctx.send("Apelido atualizado.")

    # --------------------------------------------------------------- automod
    @commands.hybrid_command(name="automod", description="Liga/desliga regras automáticas: links, convites, spam, palavroes, caps")
    @commands.guild_only()
    @commands.has_permissions(manage_guild=True)
    async def automod(self, ctx, regra: str = "", ligado: bool = True):
        cur = self.db.cget(ctx.guild.id, "automod", {})
        if not regra:
            lst = "\n".join(f"{'✅' if cur.get(r) else '▫️'} **{r}**" for r in ("links", "convites", "spam", "palavroes", "caps"))
            return await ctx.send(embed=emb("🛡️ AutoMod", lst + "\n\nUse `/automod regra true|false`.", PINK))
        regra = regra.lower().replace("ã", "a").replace("õ", "o")
        if regra not in ("links", "convites", "spam", "palavroes", "caps"):
            return await ctx.send("Regras: links, convites, spam, palavroes, caps.")
        cur[regra] = ligado
        self.db.cset(ctx.guild.id, "automod", cur)
        await ctx.send(f"AutoMod **{regra}**: {'ligado' if ligado else 'desligado'}.")

    @commands.hybrid_command(name="logs", aliases=["canallogs"], description="Define o canal onde registro punições, mensagens apagadas e entradas")
    @commands.guild_only()
    @commands.has_permissions(manage_guild=True)
    async def logs(self, ctx, canal: discord.TextChannel):
        self.db.cset(ctx.guild.id, "log_channel", canal.id)
        await ctx.send(f"Registros irão para {canal.mention}.")

    async def _automod(self, m: discord.Message) -> bool:
        rules = self.db.cget(m.guild.id, "automod", {})
        if not rules or m.author.guild_permissions.manage_messages:
            return False
        txt, why = m.content, ""
        if rules.get("convites") and INVITE.search(txt):
            why = "convite de outro servidor"
        elif rules.get("links") and LINK.search(txt) and not INVITE.search(txt):
            why = "link"
        elif rules.get("palavroes") and any(w in txt.lower() for w in BAD + self.db.cget(m.guild.id, "badwords", [])):
            why = "palavrão"
        elif rules.get("caps") and len(txt) > 12 and sum(c.isupper() for c in txt) / max(1, sum(c.isalpha() for c in txt)) > 0.75:
            why = "excesso de maiúsculas"
        elif rules.get("spam"):
            dq = self.spam[(m.guild.id, m.author.id)]
            now = time.time()
            dq.append(now)
            if len(dq) >= 6 and now - dq[-6] < 7:
                why = "spam"
        if not why:
            return False
        try:
            await m.delete()
            await m.channel.send(f"{m.author.mention} sua mensagem foi removida: {why}.", delete_after=6)
            await self.log(m.guild, f"Mensagem de {m.author} removida em {m.channel.mention}: {why}", RED, "AutoMod")
            if why == "spam":
                await m.author.timeout(dt.timedelta(minutes=5), reason="spam")
        except Exception:  # noqa: BLE001
            pass
        return True

    @commands.Cog.listener()
    async def on_message(self, m):
        if m.guild and not m.author.bot:
            await self._automod(m)

    # ------------------------------------------------------------- registros
    @commands.Cog.listener()
    async def on_message_delete(self, m):
        if m.guild and not m.author.bot and m.content:
            await self.log(m.guild, f"**{m.author}** em {m.channel.mention}:\n{m.content[:900]}", RED, "Mensagem apagada")

    @commands.Cog.listener()
    async def on_message_edit(self, a, b):
        if a.guild and not a.author.bot and a.content != b.content:
            await self.log(a.guild, f"**{a.author}** em {a.channel.mention}\nAntes: {a.content[:400]}\nDepois: {b.content[:400]}", PINK, "Mensagem editada")


async def setup(bot):
    await bot.add_cog(Moderation(bot))
