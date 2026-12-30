"""Economia, XP/níveis, loja, cassino simples, casamento e perfil (estilo Loritta/Mudae/MEE6)."""
from __future__ import annotations

import random
import time

import discord
from discord.ext import commands

from ..config import cfg
from .common import GOLD, GREEN, PINK, RED, Cog, admin_only, emb, fmt_dur, money

JOBS = [("programou um bot", 180, 420), ("vendeu bolo na rua", 120, 300), ("entregou pizzas", 150, 350), ("fez uma live", 100, 500),
        ("consertou um PC", 200, 450), ("cuidou de gatinhos", 90, 260), ("desenhou comissões", 160, 480), ("pescou um peixão", 80, 400)]


class Economy(Cog):
    cat = "economy"

    # ---------------------------------------------------------------- saldo
    @commands.hybrid_command(name="saldo", aliases=["bal", "carteira", "money"], description="Mostra seu dinheiro (ou o de alguém)")
    async def saldo(self, ctx, membro: discord.Member = None):
        m = membro or ctx.author
        u = self.db.user(m.id)
        await ctx.send(embed=emb(f"Carteira de {m.display_name}", f"Na mão: **{money(u['bal'])}**\nNo banco: **{money(u['bank'])}**", GOLD, thumb=m.display_avatar.url))

    @commands.hybrid_command(name="daily", aliases=["diario", "diário"], description="Pega seu prêmio diário (sequência dá bônus)")
    async def daily(self, ctx):
        u, now = self.db.user(ctx.author.id), time.time()
        if now - u["daily_ts"] < 20 * 3600:
            return await ctx.send(f"Você já pegou hoje. Volte em **{fmt_dur(20 * 3600 - (now - u['daily_ts']))}**.")
        streak = u["streak"] + 1 if now - u["daily_ts"] < 48 * 3600 else 1
        base = cfg.get("bot.daily", 500)
        gain = base + min(streak, 30) * 25
        self.db.set_field(ctx.author.id, "daily_ts", now)
        self.db.set_field(ctx.author.id, "streak", streak)
        self.db.add_bal(ctx.author.id, gain)
        await ctx.send(embed=emb("🎁 Prêmio diário", f"Você ganhou **{money(gain)}**!\nSequência: **{streak}** dia(s)", GREEN))

    @commands.hybrid_command(name="trabalhar", aliases=["work", "trampo"], description="Trabalha para ganhar dinheiro (a cada 30 min)")
    async def trabalhar(self, ctx):
        u, now = self.db.user(ctx.author.id), time.time()
        if now - u["work_ts"] < 1800:
            return await ctx.send(f"Você está cansado. Descanse **{fmt_dur(1800 - (now - u['work_ts']))}**.")
        job, lo, hi = random.choice(JOBS)
        gain = random.randint(lo, hi)
        self.db.set_field(ctx.author.id, "work_ts", now)
        self.db.add_bal(ctx.author.id, gain)
        await ctx.send(embed=emb("💼 Trabalho", f"Você {job} e ganhou **{money(gain)}**.", GREEN))

    @commands.hybrid_command(name="depositar", aliases=["dep"], description="Guarda dinheiro no banco (fica seguro de roubos)")
    async def depositar(self, ctx, quantia: str):
        u = self.db.user(ctx.author.id)
        n = u["bal"] if quantia.lower() in ("tudo", "all") else int(quantia) if quantia.isdigit() else 0
        if n <= 0 or not self.db.take(ctx.author.id, n):
            return await ctx.send("Quantia inválida ou você não tem tudo isso.")
        self.db.set_field(ctx.author.id, "bank", u["bank"] + n)
        await ctx.send(f"Guardei **{money(n)}** no banco.")

    @commands.hybrid_command(name="sacar", aliases=["with"], description="Tira dinheiro do banco")
    async def sacar(self, ctx, quantia: str):
        u = self.db.user(ctx.author.id)
        n = u["bank"] if quantia.lower() in ("tudo", "all") else int(quantia) if quantia.isdigit() else 0
        if n <= 0 or n > u["bank"]:
            return await ctx.send("Quantia inválida ou o banco não tem isso.")
        self.db.set_field(ctx.author.id, "bank", u["bank"] - n)
        self.db.add_bal(ctx.author.id, n)
        await ctx.send(f"Saquei **{money(n)}**.")

    @commands.hybrid_command(name="pagar", aliases=["pay", "transferir"], description="Dá dinheiro para alguém")
    async def pagar(self, ctx, membro: discord.Member, quantia: int):
        if membro.bot or membro.id == ctx.author.id or quantia <= 0:
            return await ctx.send("Não dá para pagar isso.")
        if not self.db.take(ctx.author.id, quantia):
            return await ctx.send("Você não tem dinheiro suficiente.")
        self.db.add_bal(membro.id, quantia)
        await ctx.send(f"{ctx.author.mention} pagou **{money(quantia)}** para {membro.mention}.")

    @commands.hybrid_command(name="roubar", aliases=["rob", "steal"], description="Tenta roubar alguém (pode dar errado e custar caro)")
    @commands.cooldown(1, 3600, commands.BucketType.user)
    async def roubar(self, ctx, membro: discord.Member):
        if membro.bot or membro.id == ctx.author.id:
            return await ctx.send("Alvo inválido.")
        vit, lad = self.db.user(membro.id), self.db.user(ctx.author.id)
        if vit["bal"] < 200:
            return await ctx.send("Essa pessoa está pobre demais. Deixa quieto.")
        if lad["bal"] < 200:
            return await ctx.send("Você precisa de pelo menos 200 para pagar a fiança se for pego.")
        if random.random() < 0.4:
            n = random.randint(int(vit["bal"] * 0.05), int(vit["bal"] * 0.25))
            self.db.take(membro.id, n)
            self.db.add_bal(ctx.author.id, n)
            await ctx.send(embed=emb("🥷 Roubo bem sucedido", f"Você levou **{money(n)}** de {membro.display_name}!", GREEN))
        else:
            fine = random.randint(100, min(500, lad["bal"]))
            self.db.take(ctx.author.id, fine)
            await ctx.send(embed=emb("🚔 Pego!", f"Você foi pego e pagou **{money(fine)}** de multa.", RED))

    @commands.hybrid_command(name="ricos", aliases=["richest", "topmoney", "baltop"], description="Ranking de dinheiro")
    async def ricos(self, ctx):
        rows = self.db.top_bal(10)
        if not rows:
            return await ctx.send("Ninguém tem dinheiro ainda. Use /daily!")
        out = []
        for i, r in enumerate(rows, 1):
            m = ctx.guild.get_member(r["user"]) if ctx.guild else None
            out.append(f"**{i}.** {m.display_name if m else r['user']} — {money(r['total'])}")
        await ctx.send(embed=emb("🏆 Mais ricos", "\n".join(out), GOLD))

    # ------------------------------------------------------------------- xp
    @commands.hybrid_command(name="rank", aliases=["nivel", "nível", "level", "xp"], description="Seu nível e XP neste servidor")
    @commands.guild_only()
    async def rank(self, ctx, membro: discord.Member = None):
        m = membro or ctx.author
        r = self.db.xp_row(ctx.guild.id, m.id)
        need = self.db.need(r["lvl"])
        pct = int(r["xp"] / need * 20)
        bar = "█" * pct + "░" * (20 - pct)
        await ctx.send(embed=emb(f"⭐ {m.display_name}", f"Nível **{r['lvl']}** — posição **#{self.db.rank_pos(ctx.guild.id, m.id)}**\n`{bar}` {r['xp']}/{need} XP\nMensagens: {r['msgs']}", PINK, thumb=m.display_avatar.url))

    @commands.hybrid_command(name="top", aliases=["leaderboard", "lb"], description="Ranking de nível do servidor")
    @commands.guild_only()
    async def top(self, ctx):
        rows = self.db.top_xp(ctx.guild.id, 10)
        if not rows:
            return await ctx.send("Ninguém tem XP ainda. Bora conversar!")
        out = []
        for i, r in enumerate(rows, 1):
            m = ctx.guild.get_member(r["user"])
            out.append(f"**{i}.** {m.display_name if m else r['user']} — nível {r['lvl']} ({r['xp']} xp)")
        await ctx.send(embed=emb("🏆 Ranking do servidor", "\n".join(out), GOLD))

    # ------------------------------------------------------------- perfil
    @commands.hybrid_command(name="perfil", aliases=["profile"], description="Seu cartão de perfil")
    async def perfil(self, ctx, membro: discord.Member = None):
        m = membro or ctx.author
        u = self.db.user(m.id)
        lvl = self.db.xp_row(ctx.guild.id, m.id)["lvl"] if ctx.guild else 0
        casado = f"<@{u['married']}>" if u["married"] else "solteiro(a)"
        e = emb(m.display_name, u["bio"] or "Sem sobre mim. Use /sobremim.", PINK, thumb=m.display_avatar.url)
        e.add_field(name="Dinheiro", value=money(u["bal"] + u["bank"]))
        e.add_field(name="Nível", value=str(lvl))
        e.add_field(name="Reputação", value=f"{u['rep']} ⭐")
        e.add_field(name="Estado civil", value=casado)
        if u["birthday"]:
            e.add_field(name="Aniversário", value=u["birthday"])
        await ctx.send(embed=e)

    @commands.hybrid_command(with_app_command=False, name="sobremim", aliases=["bio", "aboutme"], description="Define o texto do seu perfil")
    async def sobremim(self, ctx, *, texto: str):
        self.db.set_field(ctx.author.id, "bio", texto[:200])
        await ctx.send("Perfil atualizado.")

    @commands.hybrid_command(with_app_command=False, name="aniversario", aliases=["aniversário", "bday"], description="Registra seu aniversário (dd/mm)")
    async def aniversario(self, ctx, data: str):
        import re
        if not re.match(r"^\d{1,2}/\d{1,2}$", data):
            return await ctx.send("Use o formato dd/mm, por exemplo 25/12.")
        self.db.set_field(ctx.author.id, "birthday", data)
        await ctx.send("Anotado! Vou dar parabéns no dia.")

    @commands.hybrid_command(name="rep", aliases=["reputacao", "reputação"], description="Dá +1 de reputação para alguém (1 por dia)")
    async def rep(self, ctx, membro: discord.Member):
        u, now = self.db.user(ctx.author.id), time.time()
        if membro.id == ctx.author.id or membro.bot:
            return await ctx.send("Não pode dar rep para si mesmo ou para bot.")
        if now - u["rep_ts"] < 86400:
            return await ctx.send(f"Volte em {fmt_dur(86400 - (now - u['rep_ts']))}.")
        self.db.set_field(ctx.author.id, "rep_ts", now)
        self.db.set_field(membro.id, "rep", self.db.user(membro.id)["rep"] + 1)
        await ctx.send(f"⭐ {ctx.author.mention} deu reputação para {membro.mention}!")

    @commands.hybrid_command(name="casar", aliases=["marry"], description="Pede alguém em casamento")
    @commands.guild_only()
    async def casar(self, ctx, membro: discord.Member):
        a, b = self.db.user(ctx.author.id), self.db.user(membro.id)
        if membro.bot or membro.id == ctx.author.id:
            return await ctx.send("Escolha outra pessoa 💔")
        if a["married"] or b["married"]:
            return await ctx.send("Um dos dois já está casado(a).")
        view = _Marry(ctx.author, membro, self.db)
        view.msg = await ctx.send(f"💍 {membro.mention}, {ctx.author.mention} quer casar com você! Aceita?", view=view)

    @commands.hybrid_command(name="divorciar", aliases=["divorcio", "divórcio"], description="Termina o casamento")
    async def divorciar(self, ctx):
        u = self.db.user(ctx.author.id)
        if not u["married"]:
            return await ctx.send("Você não está casado(a).")
        self.db.set_field(u["married"], "married", 0)
        self.db.set_field(ctx.author.id, "married", 0)
        await ctx.send("💔 Divórcio concluído.")

    # --------------------------------------------------------------- loja
    @commands.hybrid_command(name="loja", aliases=["shop", "store"], description="Mostra a loja do servidor")
    @commands.guild_only()
    async def loja(self, ctx):
        rows = self.db.all("SELECT * FROM shop WHERE guild=? ORDER BY price", (ctx.guild.id,))
        if not rows:
            return await ctx.send("A loja está vazia. Um admin pode usar `/lojaadd`.")
        txt = "\n".join(f"`{r['id']}` **{r['name']}** — {money(r['price'])}" + (f" (cargo <@&{r['role']}>)" if r["role"] else "") + (f"\n   {r['descr']}" if r["descr"] else "") for r in rows)
        await ctx.send(embed=emb("🛒 Loja", txt + "\n\nCompre com `/comprar id`.", GOLD))

    @commands.hybrid_command(name="lojaadd", description="(admin) Adiciona item na loja; pode dar um cargo")
    @commands.guild_only()
    @admin_only()
    async def lojaadd(self, ctx, preco: int, nome: str, cargo: discord.Role = None, *, descricao: str = ""):
        self.db.q("INSERT INTO shop(guild,name,price,role,descr) VALUES(?,?,?,?,?)", (ctx.guild.id, nome[:40], max(1, preco), cargo.id if cargo else 0, descricao[:120]))
        await ctx.send(f"Item **{nome}** adicionado por {money(preco)}.")

    @commands.hybrid_command(with_app_command=False, name="lojadel", description="(admin) Remove item da loja")
    @commands.guild_only()
    @admin_only()
    async def lojadel(self, ctx, id: int):
        self.db.q("DELETE FROM shop WHERE guild=? AND id=?", (ctx.guild.id, id))
        await ctx.send("Removido.")

    @commands.hybrid_command(name="comprar", aliases=["buy"], description="Compra um item da loja")
    @commands.guild_only()
    async def comprar(self, ctx, id: int):
        r = self.db.one("SELECT * FROM shop WHERE guild=? AND id=?", (ctx.guild.id, id))
        if not r:
            return await ctx.send("Esse item não existe.")
        if not self.db.take(ctx.author.id, r["price"]):
            return await ctx.send("Você não tem dinheiro suficiente.")
        if r["role"]:
            role = ctx.guild.get_role(r["role"])
            try:
                await ctx.author.add_roles(role, reason="comprou na loja")
            except Exception:  # noqa: BLE001
                self.db.add_bal(ctx.author.id, r["price"])
                return await ctx.send("Não consegui dar o cargo (meu cargo precisa estar acima dele). Devolvi seu dinheiro.")
        else:
            self.db.inv_add(ctx.author.id, r["name"])
        await ctx.send(f"✅ Você comprou **{r['name']}**!")

    @commands.hybrid_command(with_app_command=False, name="inventario", aliases=["inventário", "inv"], description="Seus itens")
    async def inventario(self, ctx):
        rows = self.db.inv(ctx.author.id)
        await ctx.send(embed=emb("🎒 Inventário", "\n".join(f"{r['qty']}× {r['item']}" for r in rows) or "Vazio.", VIOLET))


class _Marry(discord.ui.View):
    def __init__(self, a, b, db) -> None:
        super().__init__(timeout=90)
        self.a, self.b, self.db, self.msg = a, b, db, None

    @discord.ui.button(label="Aceitar 💍", style=discord.ButtonStyle.success)
    async def yes(self, it, _):
        if it.user.id != self.b.id:
            return await it.response.send_message("Esse pedido não é para você.", ephemeral=True)
        self.db.set_field(self.a.id, "married", self.b.id)
        self.db.set_field(self.b.id, "married", self.a.id)
        self.stop()
        await it.response.edit_message(content=f"💒 {self.a.mention} e {self.b.mention} agora estão casados! Felicidades!", view=None)

    @discord.ui.button(label="Recusar", style=discord.ButtonStyle.danger)
    async def no(self, it, _):
        if it.user.id != self.b.id:
            return await it.response.send_message("Esse pedido não é para você.", ephemeral=True)
        self.stop()
        await it.response.edit_message(content="💔 Pedido recusado.", view=None)


async def setup(bot):
    await bot.add_cog(Economy(bot))
