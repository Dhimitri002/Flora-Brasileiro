"""Utilidades e IA: ajuda, perfil de usuário/servidor, clima, câmbio, CEP, anime, calculadora, e comandos que usam o cérebro da Flora."""
from __future__ import annotations

import ast
import asyncio
import io
import operator as op
import time

import discord
from discord.ext import commands

from . import net
from .common import PINK, VIOLET, Cog, emb, fmt_dur

_OPS = {ast.Add: op.add, ast.Sub: op.sub, ast.Mult: op.mul, ast.Div: op.truediv, ast.Pow: op.pow, ast.Mod: op.mod,
        ast.FloorDiv: op.floordiv, ast.USub: op.neg, ast.UAdd: op.pos}


def safe_calc(expr: str) -> float:
    """Calculadora segura (sem eval): + - * / ** % // e parênteses."""
    def ev(n):
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
            return n.value
        if isinstance(n, ast.BinOp) and type(n.op) in _OPS:
            a, b = ev(n.left), ev(n.right)
            if isinstance(n.op, ast.Pow) and (abs(b) > 100 or abs(a) > 1e6):
                raise ValueError("potência grande demais")
            return _OPS[type(n.op)](a, b)
        if isinstance(n, ast.UnaryOp) and type(n.op) in _OPS:
            return _OPS[type(n.op)](ev(n.operand))
        raise ValueError("expressão não permitida")
    return ev(ast.parse(expr.replace(",", ".").replace("^", "**").replace("x", "*"), mode="eval").body)


CATS = {
    "economy": ("💰 Economia e XP", "saldo daily trabalhar depositar sacar pagar roubar ricos rank top perfil sobremim rep casar divorciar loja comprar inventario aniversario"),
    "games": ("🎮 Jogos", "velha ligue4 forca adivinha quiz quizia ppt slots coinflip blackjack roleta dado"),
    "gifs": ("🎞️ Gifs e diversão", "gif reagir reacoes meme animal 8ball ship escolher porcentagem falar piada elogiar zoar  (e !abracar !beijar !carinho !tapa !dancar …)"),
    "gacha": ("💞 Colecionáveis (estilo Mudae)", "w harem im vender dar gtempo"),
    "music": ("🎵 Música", "tocar lofi pular parar pausar fila volume repetir tocando sair"),
    "moderation": ("🛡️ Moderação", "expulsar banir desbanir mutar desmutar limpar avisar avisos limparavisos limiteavisos slowmode trancar destrancar apelido automod logs"),
    "community": ("🏘️ Comunidade", "boasvindas despedida autocargo painelcargos enquete sorteio sorteios ticketpainel starboard canalsugestoes sugestao lembrar afk tag"),
    "utility": ("🧰 Utilidades e IA", "ajuda ping botinfo avatar banner usuario servidor clima dolar cep anime calc perguntar resumir traduzir corrigir imagine pesquisar explicar"),
}


class HelpSelect(discord.ui.Select):
    def __init__(self, prefix: str) -> None:
        self.prefix = prefix
        super().__init__(placeholder="Escolha uma categoria…", options=[discord.SelectOption(label=t.split(" ", 1)[1], value=k, emoji=t.split(" ", 1)[0]) for k, (t, _) in CATS.items()])

    async def callback(self, it):
        t, cmds = CATS[self.values[0]]
        await it.response.edit_message(embed=emb(t, " ".join(f"`{self.prefix}{c}`" if c.isalnum() else c for c in cmds.split(" ")) + "\n\nTodos também funcionam como **/comando**.", PINK), view=self.view)


class Utility(Cog):
    cat = "utility"

    def __init__(self, bot) -> None:
        super().__init__(bot)
        self.t0 = time.time()

    @commands.hybrid_command(name="ajuda", aliases=["help", "comandos", "h"], description="Mostra tudo que a Flora sabe fazer no Discord")
    async def ajuda(self, ctx):
        prefix = self.flora.cfg_prefix() if hasattr(self.flora, "cfg_prefix") else (ctx.prefix or "/")
        v = discord.ui.View(timeout=120)
        v.add_item(HelpSelect(prefix if ctx.prefix else "/"))
        e = emb("🌸 Flora — ajuda", "Sou uma IA: **me chame pelo nome ou mencione** e eu converso e uso minhas habilidades.\n"
                "Também tenho comandos de bot (prefixo `" + (ctx.prefix or "/") + "` ou barra `/`). Escolha uma categoria abaixo.", PINK)
        await ctx.send(embed=e, view=v)

    @commands.hybrid_command(name="ping", description="Latência do bot")
    async def ping(self, ctx):
        await ctx.send(f"🏓 Pong! {int(self.bot.latency * 1000)} ms")

    @commands.hybrid_command(name="botinfo", aliases=["sobre", "about"], description="Informações da Flora")
    async def botinfo(self, ctx):
        e = emb("🌸 Flora", "Assistente de IA estilo VTuber que também é bot do Discord.", PINK, thumb=self.bot.user.display_avatar.url)
        e.add_field(name="Servidores", value=str(len(self.bot.guilds)))
        e.add_field(name="Ligada há", value=fmt_dur(time.time() - self.t0))
        e.add_field(name="Comandos", value=str(len({c.qualified_name for c in self.bot.walk_commands()})))
        await ctx.send(embed=e)

    @commands.hybrid_command(name="avatar", aliases=["foto"], description="Mostra o avatar de alguém")
    async def avatar(self, ctx, membro: discord.Member = None):
        m = membro or ctx.author
        await ctx.send(embed=emb(m.display_name, "", PINK, image=m.display_avatar.replace(size=1024).url))

    @commands.hybrid_command(with_app_command=False, name="banner", description="Mostra o banner de alguém")
    async def banner(self, ctx, membro: discord.Member = None):
        u = await self.bot.fetch_user((membro or ctx.author).id)
        if not u.banner:
            return await ctx.send("Essa pessoa não tem banner.")
        await ctx.send(embed=emb(u.display_name, "", PINK, image=u.banner.url))

    @commands.hybrid_command(name="usuario", aliases=["usuário", "userinfo", "whois"], description="Informações de um membro")
    @commands.guild_only()
    async def usuario(self, ctx, membro: discord.Member = None):
        m = membro or ctx.author
        e = emb(str(m), "", m.color.value or VIOLET, thumb=m.display_avatar.url)
        e.add_field(name="ID", value=m.id)
        e.add_field(name="Conta criada", value=discord.utils.format_dt(m.created_at, "R"))
        e.add_field(name="Entrou aqui", value=discord.utils.format_dt(m.joined_at, "R") if m.joined_at else "?")
        e.add_field(name="Cargos", value=" ".join(r.mention for r in m.roles[1:][-8:]) or "nenhum", inline=False)
        await ctx.send(embed=e)

    @commands.hybrid_command(name="servidor", aliases=["serverinfo", "guild"], description="Informações do servidor")
    @commands.guild_only()
    async def servidor(self, ctx):
        g = ctx.guild
        e = emb(g.name, g.description or "", VIOLET, thumb=g.icon.url if g.icon else None)
        e.add_field(name="Membros", value=g.member_count)
        e.add_field(name="Canais", value=len(g.channels))
        e.add_field(name="Cargos", value=len(g.roles))
        e.add_field(name="Dono", value=f"<@{g.owner_id}>")
        e.add_field(name="Criado", value=discord.utils.format_dt(g.created_at, "R"))
        e.add_field(name="Boosts", value=g.premium_subscription_count)
        await ctx.send(embed=e)

    @commands.hybrid_command(name="clima", aliases=["tempo", "weather"], description="Previsão do tempo de uma cidade")
    async def clima(self, ctx, *, cidade: str):
        if ctx.interaction:
            await ctx.defer()
        try:
            await ctx.send(embed=emb("🌤️ Clima", await net.weather(cidade), PINK))
        except Exception:  # noqa: BLE001
            await ctx.send("Não consegui consultar o clima agora.")

    @commands.hybrid_command(name="dolar", aliases=["dólar", "cotacao", "cotação", "cambio"], description="Cotação em reais: USD, EUR, BTC, GBP, ARS, JPY")
    async def dolar(self, ctx, moeda: str = "USD"):
        try:
            await ctx.send("💱 " + await net.rates(moeda))
        except Exception:  # noqa: BLE001
            await ctx.send("Não consegui a cotação agora.")

    @commands.hybrid_command(name="cep", description="Busca um endereço pelo CEP")
    async def cep(self, ctx, codigo: str):
        try:
            await ctx.send("📮 " + await net.cep(codigo))
        except Exception:  # noqa: BLE001
            await ctx.send("CEP inválido ou serviço fora do ar.")

    @commands.hybrid_command(name="anime", description="Informações de um anime (MyAnimeList)")
    async def anime(self, ctx, *, nome: str):
        if ctx.interaction:
            await ctx.defer()
        try:
            a = await net.anime_search(nome)
        except Exception:  # noqa: BLE001
            return await ctx.send("O serviço de animes está fora do ar agora.")
        if not a:
            return await ctx.send("Não achei esse anime.")
        e = emb(a["title"], (a.get("synopsis") or "")[:700], VIOLET, image=a["images"]["jpg"]["image_url"], footer=f"{a.get('type', '')} • {a.get('episodes') or '?'} eps • {a.get('status', '')}")
        e.add_field(name="Nota", value=str(a.get("score") or "?"))
        e.add_field(name="Ano", value=str(a.get("year") or "?"))
        await ctx.send(embed=e)

    @commands.hybrid_command(name="calc", aliases=["calcular", "calcula"], description="Calculadora")
    async def calc(self, ctx, *, conta: str):
        try:
            r = safe_calc(conta)
            await ctx.send(f"🧮 `{conta}` = **{round(r, 8):g}**")
        except Exception:  # noqa: BLE001
            await ctx.send("Não entendi essa conta. Use números e + - * / ** % ( ).")

    # ------------------------------------------------------------------- IA
    @commands.hybrid_command(name="perguntar", aliases=["ask", "ia"], description="Pergunte qualquer coisa à Flora")
    async def perguntar(self, ctx, *, pergunta: str):
        if ctx.interaction:
            await ctx.defer()
        t = await self.ask_llm(pergunta[:1500], "Você é a Flora, assistente simpática. Responda em português do Brasil, direto, em até 6 linhas.", 400)
        await ctx.send(discord.utils.escape_mentions(t)[:1900])

    @commands.hybrid_command(with_app_command=False, name="explicar", aliases=["explain"], description="Explica um assunto de forma simples")
    async def explicar(self, ctx, *, assunto: str):
        if ctx.interaction:
            await ctx.defer()
        t = await self.ask_llm(f"Explique de forma simples e curta (como para um amigo): {assunto[:300]}", max_tokens=350)
        await ctx.send(discord.utils.escape_mentions(t)[:1900])

    @commands.hybrid_command(name="traduzir", aliases=["translate", "tr"], description="Traduz um texto para o idioma pedido")
    async def traduzir(self, ctx, idioma: str, *, texto: str):
        if ctx.interaction:
            await ctx.defer()
        t = await self.ask_llm(f"Traduza para {idioma[:20]} e responda SÓ com a tradução:\n{texto[:1500]}", max_tokens=500)
        await ctx.send(discord.utils.escape_mentions(t)[:1900])

    @commands.hybrid_command(with_app_command=False, name="corrigir", aliases=["fixtext"], description="Corrige ortografia e gramática")
    async def corrigir(self, ctx, *, texto: str):
        if ctx.interaction:
            await ctx.defer()
        t = await self.ask_llm(f"Corrija ortografia e gramática, mantendo o sentido. Responda só com o texto corrigido:\n{texto[:1500]}", max_tokens=500)
        await ctx.send(discord.utils.escape_mentions(t)[:1900])

    @commands.hybrid_command(name="resumir", aliases=["tldr", "resumo"], description="Resume as últimas mensagens do canal")
    @commands.guild_only()
    async def resumir(self, ctx, quantidade: int = 40):
        if ctx.interaction:
            await ctx.defer()
        msgs = [m async for m in ctx.channel.history(limit=max(5, min(150, quantidade)))]
        text = "\n".join(f"{m.author.display_name}: {m.clean_content[:200]}" for m in reversed(msgs) if not m.author.bot and m.clean_content)
        if len(text) < 40:
            return await ctx.send("Não tem conversa suficiente para resumir.")
        t = await self.ask_llm("Resuma esta conversa de Discord em até 6 tópicos curtos, em português:\n" + text[:6000], max_tokens=350)
        await ctx.send(embed=emb("📝 Resumo da conversa", discord.utils.escape_mentions(t)[:3800], VIOLET))

    @commands.hybrid_command(name="pesquisar", aliases=["search", "google"], description="Pesquisa na internet e resume")
    async def pesquisar(self, ctx, *, busca: str):
        if ctx.interaction:
            await ctx.defer()
        try:
            res = await self.flora.tools.call("web_search", {"query": busca[:150]}, __import__("flora.tools.registry", fromlist=["Ctx"]).Ctx(source="discord", is_owner=False))
            t = await self.ask_llm(f"Pergunta: {busca}\nResultados da busca:\n{res[:3500]}\n\nResponda em português em até 5 linhas, só com o que está nos resultados.", max_tokens=350)
        except Exception as e:  # noqa: BLE001
            return await ctx.send(f"A pesquisa falhou: {str(e)[:100]}")
        await ctx.send(discord.utils.escape_mentions(t)[:1900])

    @commands.hybrid_command(name="imagine", aliases=["imagem", "desenhar"], description="A Flora gera uma imagem (gerador gratuito)")
    @commands.cooldown(1, 30, commands.BucketType.user)
    async def imagine(self, ctx, *, descricao: str):
        if ctx.interaction:
            await ctx.defer()
        else:
            await ctx.typing()
        from ..providers import image as imagegen
        try:
            files = await asyncio.to_thread(imagegen.generate_many, descricao[:300], 1)
        except Exception as e:  # noqa: BLE001
            return await ctx.send(f"Não consegui gerar agora: {str(e)[:150]}")
        path = imagegen.IMG_DIR / files[0]
        if not path.exists():
            return await ctx.send("Gerei, mas não achei o arquivo.")
        await ctx.send(content=f"🎨 **{descricao[:150]}**", file=discord.File(str(path)))


async def setup(bot):
    await bot.add_cog(Utility(bot))
