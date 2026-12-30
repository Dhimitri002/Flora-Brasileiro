"""Colecionar personagens estilo Mudae: /w sorteia, botão para reivindicar, /harem, /trocar, /vender, /divorcio.

Os personagens vêm do MyAnimeList (API Jikan, grátis). O 'valor' depende da popularidade do personagem.
"""
from __future__ import annotations

import time

import discord
from discord.ext import commands

from . import net
from .common import GOLD, PINK, Cog, emb, fmt_dur, money

ROLLS = 10             # sorteios por hora
RESET = 3600
CLAIM_CD = 3 * 3600    # um casamento (claim) a cada 3 horas


def char_value(fav: int) -> int:
    return int(80 + min(fav, 60000) ** 0.62 * 1.4)


def rarity(v: int) -> str:
    return "💎 Lendário" if v > 1500 else "🥇 Épico" if v > 700 else "🥈 Raro" if v > 300 else "🥉 Comum"


class ClaimView(discord.ui.View):
    def __init__(self, cog, guild_id, ch, author) -> None:
        super().__init__(timeout=45)
        self.cog, self.guild_id, self.ch, self.msg, self.owner = cog, guild_id, ch, None, 0
        self.rolled_by = author

    @discord.ui.button(label="Reivindicar 💖", style=discord.ButtonStyle.success)
    async def claim(self, it, button):
        db = self.cog.db
        st = self.cog.state(self.guild_id, it.user.id)
        now = time.time()
        if self.owner:
            return await it.response.send_message("Esse personagem já tem dono.", ephemeral=True)
        if now - st["claim_ts"] < CLAIM_CD:
            return await it.response.send_message(f"Seu próximo claim em **{fmt_dur(CLAIM_CD - (now - st['claim_ts']))}**.", ephemeral=True)
        # atômico: só reivindica se ninguém levou antes
        cur = db.q("UPDATE chars SET owner=?, ts=? WHERE guild=? AND cid=? AND owner=0", (it.user.id, now, self.guild_id, self.ch["cid"]))
        if cur.rowcount != 1:
            return await it.response.send_message("Alguém foi mais rápido!", ephemeral=True)
        db.q("UPDATE gstate SET claim_ts=? WHERE guild=? AND user=?", (now, self.guild_id, it.user.id))
        self.owner = it.user.id
        button.disabled = True
        button.label = f"De {it.user.display_name}"
        e = it.message.embeds[0]
        e.color = GOLD
        e.set_footer(text=f"💖 Reivindicado por {it.user.display_name}")
        self.stop()
        await it.response.edit_message(embed=e, view=self)

    async def on_timeout(self):
        if self.msg:
            for c in self.children:
                c.disabled = True
            try:
                await self.msg.edit(view=self)
            except Exception:  # noqa: BLE001
                pass


class Gacha(Cog):
    cat = "gacha"

    def state(self, guild: int, uid: int):
        self.db.q("INSERT OR IGNORE INTO gstate(guild,user,rolls,reset_ts) VALUES(?,?,?,?)", (guild, uid, ROLLS, time.time()))
        r = self.db.one("SELECT * FROM gstate WHERE guild=? AND user=?", (guild, uid))
        if time.time() - r["reset_ts"] >= RESET:
            self.db.q("UPDATE gstate SET rolls=?, reset_ts=? WHERE guild=? AND user=?", (ROLLS, time.time(), guild, uid))
            r = self.db.one("SELECT * FROM gstate WHERE guild=? AND user=?", (guild, uid))
        return r

    @commands.hybrid_command(name="w", aliases=["waifu", "sortear", "wa", "ha", "husbando"], description="Sorteia um personagem para reivindicar")
    @commands.guild_only()
    async def w(self, ctx):
        if ctx.interaction:
            await ctx.defer()
        st = self.state(ctx.guild.id, ctx.author.id)
        if st["rolls"] <= 0:
            return await ctx.send(f"Seus sorteios acabaram. Voltam em **{fmt_dur(RESET - (time.time() - st['reset_ts']))}**.")
        ch = None
        for _ in range(4):          # evita personagem sem foto ou já repetido
            try:
                c = await net.random_character()
            except Exception:  # noqa: BLE001
                continue
            if c["image"] and "questionmark" not in c["image"]:
                ch = c
                break
        if not ch:
            return await ctx.send("Não consegui sortear agora (o serviço de personagens está lento). Tente de novo.")
        self.db.q("UPDATE gstate SET rolls=rolls-1 WHERE guild=? AND user=?", (ctx.guild.id, ctx.author.id))
        val = char_value(ch["favorites"])
        self.db.q("INSERT OR IGNORE INTO chars(guild,cid,name,series,image,value) VALUES(?,?,?,?,?,?)", (ctx.guild.id, ch["cid"], ch["name"], ch["series"], ch["image"], val))
        row = self.db.one("SELECT * FROM chars WHERE guild=? AND cid=?", (ctx.guild.id, ch["cid"]))
        e = emb(row["name"], f"{row['series']}\n{rarity(row['value'])} • valor **{money(row['value'])}**", PINK, image=row["image"], footer=f"{st['rolls'] - 1} sorteios restantes")
        if row["owner"]:
            e.set_footer(text=f"💖 Pertence a {ctx.guild.get_member(row['owner']) or row['owner']}")
            return await ctx.send(embed=e)
        v = ClaimView(self, ctx.guild.id, row, ctx.author)
        v.msg = await ctx.send(embed=e, view=v)

    @commands.hybrid_command(name="harem", aliases=["mm", "colecao", "coleção"], description="Seus personagens (ou os de outra pessoa)")
    @commands.guild_only()
    async def harem(self, ctx, membro: discord.Member = None):
        m = membro or ctx.author
        rows = self.db.all("SELECT * FROM chars WHERE guild=? AND owner=? ORDER BY value DESC", (ctx.guild.id, m.id))
        if not rows:
            return await ctx.send(f"{m.display_name} ainda não reivindicou ninguém. Use `/w`!")
        total = sum(r["value"] for r in rows)
        txt = "\n".join(f"**{r['name']}** — {r['series'][:30]} ({r['value']})" for r in rows[:20])
        e = emb(f"💞 Coleção de {m.display_name}", txt + (f"\n… e mais {len(rows) - 20}" if len(rows) > 20 else ""), PINK, thumb=rows[0]["image"])
        e.set_footer(text=f"{len(rows)} personagens • valor total {total}")
        await ctx.send(embed=e)

    @commands.hybrid_command(name="im", aliases=["personagem", "charinfo"], description="Mostra um personagem pelo nome")
    @commands.guild_only()
    async def im(self, ctx, *, nome: str):
        r = self.db.one("SELECT * FROM chars WHERE guild=? AND name LIKE ? ORDER BY value DESC", (ctx.guild.id, f"%{nome}%"))
        if not r:
            return await ctx.send("Esse personagem ainda não foi sorteado neste servidor.")
        dono = f"<@{r['owner']}>" if r["owner"] else "sem dono"
        await ctx.send(embed=emb(r["name"], f"{r['series']}\n{rarity(r['value'])} • {money(r['value'])}\nDono: {dono}", PINK, image=r["image"]))

    @commands.hybrid_command(name="vender", aliases=["sellchar", "divorce"], description="Vende um personagem seu pelo valor dele")
    @commands.guild_only()
    async def vender(self, ctx, *, nome: str):
        r = self.db.one("SELECT * FROM chars WHERE guild=? AND owner=? AND name LIKE ? ORDER BY value DESC", (ctx.guild.id, ctx.author.id, f"%{nome}%"))
        if not r:
            return await ctx.send("Você não tem ninguém com esse nome.")
        self.db.q("UPDATE chars SET owner=0 WHERE guild=? AND cid=?", (ctx.guild.id, r["cid"]))
        self.db.add_bal(ctx.author.id, r["value"])
        await ctx.send(f"Você vendeu **{r['name']}** por **{money(r['value'])}**. Ele(a) voltou para o sorteio.")

    @commands.hybrid_command(with_app_command=False, name="dar", aliases=["givechar"], description="Dá um personagem para outra pessoa")
    @commands.guild_only()
    async def dar(self, ctx, membro: discord.Member, *, nome: str):
        r = self.db.one("SELECT * FROM chars WHERE guild=? AND owner=? AND name LIKE ?", (ctx.guild.id, ctx.author.id, f"%{nome}%"))
        if not r or membro.bot:
            return await ctx.send("Não deu para fazer isso.")
        self.db.q("UPDATE chars SET owner=? WHERE guild=? AND cid=?", (membro.id, ctx.guild.id, r["cid"]))
        await ctx.send(f"💝 {ctx.author.mention} deu **{r['name']}** para {membro.mention}!")

    @commands.hybrid_command(with_app_command=False, name="gtempo", aliases=["rolls", "tu"], description="Quanto falta para seus sorteios e claim voltarem")
    @commands.guild_only()
    async def gtempo(self, ctx):
        st = self.state(ctx.guild.id, ctx.author.id)
        claim = max(0, CLAIM_CD - (time.time() - st["claim_ts"]))
        await ctx.send(f"🎲 Sorteios: **{st['rolls']}/{ROLLS}** (reinicia em {fmt_dur(RESET - (time.time() - st['reset_ts']))})\n💖 Claim: " + ("**disponível!**" if not claim else f"em {fmt_dur(claim)}"))


async def setup(bot):
    await bot.add_cog(Gacha(bot))
