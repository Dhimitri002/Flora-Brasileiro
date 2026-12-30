"""Diversão: gifs de reação (nekos.best), busca de gifs (Tenor/Giphy), memes, bichinhos, 8ball, ship e brincadeiras."""
from __future__ import annotations

import hashlib
import random

import discord
from discord.ext import commands

from . import net
from .common import PINK, VIOLET, Cog, emb

PT_ACTIONS = {
    "abracar": "hug", "abraço": "hug", "abraco": "hug", "beijar": "kiss", "beijo": "kiss", "carinho": "pat", "cafune": "pat", "cafuné": "pat",
    "tapa": "slap", "tapao": "slap", "cutucar": "poke", "morder": "bite", "mordida": "bite", "socar": "punch", "soco": "punch",
    "acenar": "wave", "tchau": "wave", "oi": "wave", "toca": "highfive", "tocaaqui": "highfive", "alimentar": "feed", "cocegas": "tickle",
    "cócegas": "tickle", "chutar": "kick", "piscar": "wink", "chorar": "cry", "rir": "laugh", "dancar": "dance", "dançar": "dance",
    "corar": "blush", "sorrir": "smile", "emburrar": "pout", "dormir": "sleep", "pensar": "think", "shrug": "shrug", "tedio": "bored",
    "tédio": "bored", "feliz": "happy", "facepalm": "facepalm", "arremessar": "yeet", "comer": "nom", "encarar": "stare", "joinha": "thumbsup",
    "concordar": "nod", "negar": "nope", "aconchegar": "cuddle", "maodada": "handhold", "mãodada": "handhold", "atirar": "shoot",
}
SOLO = {"cry", "laugh", "dance", "blush", "smile", "pout", "sleep", "think", "shrug", "bored", "happy", "facepalm", "nom", "smug", "nod", "nope", "thumbsup"}
BALL = ["Com certeza!", "Sem dúvida.", "Tudo indica que sim.", "Provavelmente sim.", "Talvez...", "Pergunte de novo mais tarde.",
        "Não conte com isso.", "Minha resposta é não.", "Duvido muito.", "Jamais.", "Pode apostar!", "As estrelas dizem que não."]


class Fun(Cog):
    cat = "gifs"

    def __init__(self, bot) -> None:
        super().__init__(bot)
        # um comando de prefixo para cada ação (!abracar @fulano). No slash existe só o /reagir, para não estourar o limite de 100.
        for pt, en in {**PT_ACTIONS, **{k: k for k in net.REACTIONS}}.items():
            if bot.get_command(pt):
                continue
            bot.add_command(self._make(pt, en))

    def _make(self, name: str, kind: str):
        async def cmd(ctx, membro: discord.Member = None):
            await self._react(ctx, kind, membro)
        cmd.__name__ = f"react_{name}"
        c = commands.Command(cmd, name=name, hidden=True)
        c.cog = self
        return c

    async def _react(self, ctx, kind: str, membro):
        if kind not in net.REACTIONS:
            return await ctx.send("Não conheço essa reação. Veja `/reacoes`.")
        try:
            url, anime = await net.reaction_gif(kind)
        except Exception:  # noqa: BLE001
            return await ctx.send("Não consegui achar um gif agora (a internet ou o serviço falhou).")
        verb = net.REACTIONS[kind]
        if kind in SOLO or not membro:
            txt = f"**{ctx.author.display_name}** {verb}" if kind in SOLO else f"**{ctx.author.display_name}** {verb} ... ninguém? Mencione alguém!"
        else:
            txt = f"**{ctx.author.display_name}** {verb} **{membro.display_name}**"
        await ctx.send(embed=emb("", txt, PINK, image=url, footer=anime and f"anime: {anime}"))

    @commands.hybrid_command(name="reagir", aliases=["reaction", "react"], description="Gif de reação: abraço, beijo, carinho, tapa, dançar, chorar...")
    async def reagir(self, ctx, acao: str, membro: discord.Member = None):
        if ctx.interaction:
            await ctx.defer()
        a = acao.lower()
        await self._react(ctx, PT_ACTIONS.get(a, a), membro)

    @reagir.autocomplete("acao")
    async def _ac(self, it, cur):
        names = sorted(set(PT_ACTIONS) | set(net.REACTIONS))
        return [discord.app_commands.Choice(name=n, value=n) for n in names if cur.lower() in n][:25]

    @commands.hybrid_command(with_app_command=False, name="reacoes", aliases=["reações"], description="Lista as reações disponíveis")
    async def reacoes(self, ctx):
        await ctx.send(embed=emb("Reações", "Use `/reagir ação @alguém` ou `!ação @alguém`.\n" + ", ".join(sorted(set(PT_ACTIONS))), VIOLET))

    @commands.hybrid_command(name="gif", description="Procura um gif na internet e manda aqui")
    async def gif(self, ctx, *, busca: str):
        if ctx.interaction:
            await ctx.defer()
        url = await net.search_gif(busca)
        if not url:
            return await ctx.send("Não achei nenhum gif. (Para buscar melhor, coloque uma chave do Tenor ou Giphy na Flora.)")
        await ctx.send(embed=emb("", "", PINK, image=url, footer=f"gif: {busca[:40]}"))

    @commands.hybrid_command(name="meme", description="Um meme brasileiro aleatório")
    async def meme(self, ctx):
        if ctx.interaction:
            await ctx.defer()
        try:
            url, title = await net.meme()
        except Exception:  # noqa: BLE001
            return await ctx.send("Os memes estão de folga agora.")
        await ctx.send(embed=emb(title[:200], "", PINK, image=url))

    @commands.hybrid_command(name="animal", aliases=["gato", "cachorro", "raposa", "pato"], description="Foto de bichinho: gato, cachorro, raposa ou pato")
    async def animal(self, ctx, tipo: str = ""):
        if ctx.interaction:
            await ctx.defer()
        t = (tipo or ctx.invoked_with or "gato").lower()
        t = t if t in ("gato", "cachorro", "raposa", "pato") else random.choice(["gato", "cachorro", "raposa", "pato"])
        try:
            await ctx.send(embed=emb(f"🐾 {t.capitalize()}", "", PINK, image=await net.animal(t)))
        except Exception:  # noqa: BLE001
            await ctx.send("O bichinho fugiu 😿 (serviço fora do ar).")

    @commands.hybrid_command(name="8ball", aliases=["bola8", "pergunta"], description="Pergunte à bola mágica")
    async def ball(self, ctx, *, pergunta: str):
        await ctx.send(f"🎱 **{pergunta[:150]}**\n{random.choice(BALL)}")

    @commands.hybrid_command(name="ship", description="Calcula a compatibilidade entre duas pessoas")
    async def ship(self, ctx, pessoa1: discord.Member, pessoa2: discord.Member = None):
        b = pessoa2 or ctx.author
        h = int(hashlib.md5("".join(sorted([str(pessoa1.id), str(b.id)])).encode()).hexdigest(), 16) % 101
        bar = "💗" * (h // 10) + "🖤" * (10 - h // 10)
        msg = "Almas gêmeas!" if h > 85 else "Dá para rolar!" if h > 60 else "Só amizade, talvez." if h > 35 else "Hmm... difícil."
        await ctx.send(embed=emb("💘 Ship", f"**{pessoa1.display_name}** + **{b.display_name}**\n{bar} **{h}%**\n{msg}", PINK))

    @commands.hybrid_command(name="escolher", aliases=["choose", "escolha"], description="Escolhe entre opções separadas por vírgula ou 'ou'")
    async def escolher(self, ctx, *, opcoes: str):
        parts = [p.strip() for p in opcoes.replace(" ou ", ",").split(",") if p.strip()]
        if len(parts) < 2:
            return await ctx.send("Dê pelo menos duas opções.")
        await ctx.send(f"🤔 Eu escolho: **{random.choice(parts)}**")

    @commands.hybrid_command(with_app_command=False, name="porcentagem", aliases=["quanto", "medidor"], description="Mede quanto alguém é alguma coisa (brincadeira)")
    async def porcentagem(self, ctx, membro: discord.Member, *, coisa: str):
        h = int(hashlib.md5(f"{membro.id}{coisa.lower()}".encode()).hexdigest(), 16) % 101
        await ctx.send(f"📊 {membro.display_name} é **{h}%** {coisa[:40]}")

    @commands.hybrid_command(name="falar", aliases=["say", "diga"], description="A Flora fala o que você mandar")
    async def falar(self, ctx, *, texto: str):
        safe = discord.utils.escape_mentions(texto)[:1500]
        if ctx.interaction:
            await ctx.send("Enviado.", ephemeral=True)
            await ctx.channel.send(safe)
        else:
            try:
                await ctx.message.delete()
            except Exception:  # noqa: BLE001
                pass
            await ctx.send(safe)

    @commands.hybrid_command(name="piada", aliases=["joke"], description="Conta uma piada nova")
    async def piada(self, ctx, *, tema: str = ""):
        if ctx.interaction:
            await ctx.defer()
        t = await self.ask_llm(f"Conte uma piada curta e leve em português do Brasil{(' sobre ' + tema[:60]) if tema else ''}. Sem ofender ninguém.", max_tokens=150)
        await ctx.send(t[:1800])

    @commands.hybrid_command(with_app_command=False, name="elogiar", aliases=["compliment"], description="A Flora elogia alguém")
    async def elogiar(self, ctx, membro: discord.Member):
        if ctx.interaction:
            await ctx.defer()
        t = await self.ask_llm(f"Escreva um elogio carinhoso e criativo de 1 frase para {membro.display_name}.", max_tokens=80)
        await ctx.send(f"{membro.mention} {t[:300]}")

    @commands.hybrid_command(with_app_command=False, name="zoar", aliases=["roast"], description="Uma zoeira leve e amigável com alguém")
    async def zoar(self, ctx, membro: discord.Member):
        if ctx.interaction:
            await ctx.defer()
        t = await self.ask_llm(f"Faça uma zoeira leve, engraçada e AMIGÁVEL de 1 frase com {membro.display_name}. Nada de ofensas pesadas, aparência, família ou preconceito.", max_tokens=80)
        await ctx.send(f"{membro.mention} {t[:300]}")


async def setup(bot):
    await bot.add_cog(Fun(bot))
