"""Jogos: velha, forca, quiz (e quiz feito pela IA), pedra-papel-tesoura, slots, cara ou coroa, blackjack, adivinha, ligue-4, roleta."""
from __future__ import annotations

import asyncio
import json
import random
import re
import unicodedata

import discord
from discord.ext import commands

from .common import GOLD, GREEN, PINK, RED, VIOLET, Cog, emb, money

# ======================================================================= lógica pura (testável)
LINES = [(0, 1, 2), (3, 4, 5), (6, 7, 8), (0, 3, 6), (1, 4, 7), (2, 5, 8), (0, 4, 8), (2, 4, 6)]


def ttt_winner(b: list[str]) -> str:
    for a, c, d in LINES:
        if b[a] and b[a] == b[c] == b[d]:
            return b[a]
    return "tie" if all(b) else ""


def ttt_best(b: list[str], me: str = "O", other: str = "X") -> int:
    """Jogada perfeita (minimax). Usada quando a pessoa joga contra a Flora."""
    def score(bd, turn, depth):
        w = ttt_winner(bd)
        if w == me:
            return 10 - depth
        if w == other:
            return depth - 10
        if w == "tie":
            return 0
        best = -99 if turn == me else 99
        for i in range(9):
            if not bd[i]:
                bd[i] = turn
                s = score(bd, other if turn == me else me, depth + 1)
                bd[i] = ""
                best = max(best, s) if turn == me else min(best, s)
        return best
    moves = [(i, None) for i in range(9) if not b[i]]
    best_i, best_s = moves[0][0], -99
    random.shuffle(moves)
    for i, _ in moves:
        b[i] = me
        s = score(b, other, 1)
        b[i] = ""
        if s > best_s:
            best_i, best_s = i, s
    return best_i


def c4_winner(g: list[list[int]]) -> int:
    R, C = len(g), len(g[0])
    for r in range(R):
        for c in range(C):
            p = g[r][c]
            if not p:
                continue
            for dr, dc in ((0, 1), (1, 0), (1, 1), (1, -1)):
                if all(0 <= r + dr * k < R and 0 <= c + dc * k < C and g[r + dr * k][c + dc * k] == p for k in range(4)):
                    return p
    return -1 if all(g[0]) else 0


def hand_value(cards: list[str]) -> int:
    tot, aces = 0, 0
    for c in cards:
        r = c[:-1]
        if r == "A":
            aces += 1
            tot += 11
        elif r in ("J", "Q", "K"):
            tot += 10
        else:
            tot += int(r)
    while tot > 21 and aces:
        tot -= 10
        aces -= 1
    return tot


def norm(s: str) -> str:
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()


WORDS = {
    "animais": ["elefante", "girafa", "cachorro", "borboleta", "tartaruga", "golfinho", "papagaio", "jacare", "coruja", "camelo", "pinguim", "esquilo"],
    "comidas": ["brigadeiro", "feijoada", "pastel", "coxinha", "macarrao", "sorvete", "chocolate", "tapioca", "pipoca", "hamburguer", "abacaxi", "melancia"],
    "objetos": ["computador", "geladeira", "guarda-chuva", "televisao", "violao", "bicicleta", "telefone", "janela", "espelho", "mochila", "relogio", "teclado"],
    "lugares": ["biblioteca", "aeroporto", "montanha", "floresta", "praia", "castelo", "hospital", "cachoeira", "deserto", "escola", "museu", "cinema"],
    "games": ["minecraft", "pokemon", "zelda", "fortnite", "valorant", "terraria", "undertale", "roblox", "overwatch", "stardew"],
}

QUIZ = [
    ("Qual é a capital do Brasil?", ["Brasília", "Rio de Janeiro", "São Paulo", "Salvador"]),
    ("Quantos planetas tem o Sistema Solar?", ["8", "9", "7", "10"]),
    ("Quem pintou a Mona Lisa?", ["Leonardo da Vinci", "Michelangelo", "Van Gogh", "Picasso"]),
    ("Qual o maior oceano do mundo?", ["Pacífico", "Atlântico", "Índico", "Ártico"]),
    ("Qual é o maior animal terrestre?", ["Elefante africano", "Girafa", "Rinoceronte", "Hipopótamo"]),
    ("Em que ano o Brasil foi descoberto pelos portugueses?", ["1500", "1492", "1822", "1889"]),
    ("Qual elemento químico tem símbolo O?", ["Oxigênio", "Ouro", "Osmio", "Ozônio"]),
    ("Quantos lados tem um hexágono?", ["6", "5", "7", "8"]),
    ("Qual é o rio mais extenso do Brasil?", ["Amazonas", "São Francisco", "Paraná", "Tocantins"]),
    ("Quem escreveu Dom Casmurro?", ["Machado de Assis", "José de Alencar", "Clarice Lispector", "Monteiro Lobato"]),
    ("Qual é o menor país do mundo?", ["Vaticano", "Mônaco", "Malta", "San Marino"]),
    ("Qual planeta é conhecido como planeta vermelho?", ["Marte", "Vênus", "Júpiter", "Mercúrio"]),
    ("Quantos jogadores tem um time de futebol em campo?", ["11", "10", "12", "9"]),
    ("Qual é o animal mais rápido do mundo?", ["Guepardo", "Leão", "Falcão-peregrino no solo", "Cavalo"]),
    ("Qual a linguagem de programação com logotipo de cobra?", ["Python", "Java", "Ruby", "Go"]),
    ("Quem criou o Linux?", ["Linus Torvalds", "Bill Gates", "Steve Jobs", "Dennis Ritchie"]),
    ("Qual é o resultado de 7 x 8?", ["56", "54", "48", "64"]),
    ("Qual gás as plantas absorvem na fotossíntese?", ["Gás carbônico", "Oxigênio", "Nitrogênio", "Hélio"]),
    ("Em qual continente fica o Egito?", ["África", "Ásia", "Europa", "Oceania"]),
    ("Qual é a moeda do Japão?", ["Iene", "Won", "Yuan", "Rupia"]),
    ("Qual jogo tem o personagem Steve e criaturas chamadas Creepers?", ["Minecraft", "Roblox", "Terraria", "Fortnite"]),
    ("Qual Pokémon é o número 25 da Pokédex?", ["Pikachu", "Charmander", "Eevee", "Bulbasaur"]),
    ("Qual é o instrumento que tem 88 teclas?", ["Piano", "Órgão", "Acordeão", "Teclado de 61 teclas"]),
    ("Quantos continentes existem (modelo mais usado no Brasil)?", ["6", "5", "7", "8"]),
    ("Qual é o ponto de ebulição da água ao nível do mar?", ["100 °C", "90 °C", "120 °C", "80 °C"]),
    ("Qual país tem o formato de uma bota?", ["Itália", "Grécia", "Espanha", "Portugal"]),
    ("Quem é o autor de 'O Pequeno Príncipe'?", ["Antoine de Saint-Exupéry", "Júlio Verne", "Victor Hugo", "Charles Dickens"]),
    ("Qual osso é o maior do corpo humano?", ["Fêmur", "Tíbia", "Úmero", "Coluna"]),
    ("Quanto é a raiz quadrada de 144?", ["12", "14", "11", "16"]),
    ("Qual é o planeta mais próximo do Sol?", ["Mercúrio", "Vênus", "Terra", "Marte"]),
]
SLOT = ["🍒", "🍋", "🍇", "🔔", "💎", "7️⃣"]


# ======================================================================= views
class TTTView(discord.ui.View):
    def __init__(self, p1, p2, bet, db, vs_bot=False) -> None:
        super().__init__(timeout=180)
        self.p = [p1, p2]
        self.bet, self.db, self.vs_bot = bet, db, vs_bot
        self.b = [""] * 9
        self.turn = 0
        self.msg = None
        for i in range(9):
            self.add_item(_Cell(i))

    def text(self, extra=""):
        sym = "❌" if self.turn == 0 else "⭕"
        return f"**Jogo da velha** — {self.p[0].mention} ❌ vs {self.p[1].mention} ⭕" + (f" (aposta {money(self.bet)})" if self.bet else "") + f"\nVez de {self.p[self.turn].mention} {sym}" + (f"\n{extra}" if extra else "")

    async def play(self, it: discord.Interaction, i: int):
        if it.user.id != self.p[self.turn].id:
            return await it.response.send_message("Não é a sua vez.", ephemeral=True)
        if self.b[i]:
            return await it.response.send_message("Casa ocupada.", ephemeral=True)
        self._mark(i)
        res = ttt_winner(self.b)
        if not res and self.vs_bot:
            self._mark(ttt_best(self.b))
            res = ttt_winner(self.b)
        await self._after(it, res)

    def _mark(self, i):
        self.b[i] = "X" if self.turn == 0 else "O"
        btn = self.children[i]
        btn.label = "X" if self.turn == 0 else "O"
        btn.style = discord.ButtonStyle.danger if self.turn == 0 else discord.ButtonStyle.primary
        btn.disabled = True
        self.turn ^= 1

    async def _after(self, it, res):
        if not res:
            return await it.response.edit_message(content=self.text(), view=self)
        for c in self.children:
            c.disabled = True
        self.stop()
        if res == "tie":
            if self.bet:
                for p in self.p:
                    if not p.bot:
                        self.db.add_bal(p.id, self.bet)
            return await it.response.edit_message(content=f"**Deu velha!** 🤝", view=self)
        w = self.p[0 if res == "X" else 1]
        if self.bet and not w.bot:
            self.db.add_bal(w.id, self.bet * 2)
        await it.response.edit_message(content=f"🏆 {w.mention} venceu o jogo da velha!" + (f" Ganhou **{money(self.bet * 2)}**." if self.bet and not w.bot else ""), view=self)

    async def on_timeout(self):
        if self.bet:        # ninguém jogou: devolve as apostas
            for p in self.p:
                if not p.bot:
                    self.db.add_bal(p.id, self.bet)
        for c in self.children:
            c.disabled = True
        try:
            await self.msg.edit(content="⌛ Tempo esgotado. Apostas devolvidas.", view=self)
        except Exception:  # noqa: BLE001
            pass


class _Cell(discord.ui.Button):
    def __init__(self, i):
        super().__init__(label="\u200b", style=discord.ButtonStyle.secondary, row=i // 3)
        self.i = i

    async def callback(self, it):
        await self.view.play(it, self.i)


class AcceptView(discord.ui.View):
    """Convite de desafio: só o desafiado pode aceitar."""
    def __init__(self, target, timeout=60) -> None:
        super().__init__(timeout=timeout)
        self.target, self.ok = target, None

    @discord.ui.button(label="Aceitar", style=discord.ButtonStyle.success)
    async def yes(self, it, _):
        if it.user.id != self.target.id:
            return await it.response.send_message("Esse desafio não é para você.", ephemeral=True)
        self.ok = True
        self.stop()
        await it.response.defer()

    @discord.ui.button(label="Recusar", style=discord.ButtonStyle.danger)
    async def no(self, it, _):
        if it.user.id != self.target.id:
            return await it.response.send_message("Esse desafio não é para você.", ephemeral=True)
        self.ok = False
        self.stop()
        await it.response.defer()


class BJView(discord.ui.View):
    def __init__(self, user, bet, db) -> None:
        super().__init__(timeout=120)
        self.user, self.bet, self.db = user, bet, db
        self.deck = [r + s for r in "A23456789JQK" for s in "♠♥♦♣"] + [("10" + s) for s in "♠♥♦♣"]
        random.shuffle(self.deck)
        self.me = [self.deck.pop(), self.deck.pop()]
        self.bot = [self.deck.pop(), self.deck.pop()]
        self.done = False
        self.msg = None

    def render(self, reveal=False, footer=""):
        d = " ".join(self.bot) if reveal else f"{self.bot[0]} ❓"
        e = emb("🃏 Blackjack", color=GOLD)
        e.add_field(name=f"Você ({hand_value(self.me)})", value=" ".join(self.me))
        e.add_field(name=f"Flora ({hand_value(self.bot) if reveal else '?'})", value=d)
        if footer:
            e.set_footer(text=footer)
        return e

    async def finish(self, it, note, payout):
        self.done = True
        for c in self.children:
            c.disabled = True
        if payout:
            self.db.add_bal(self.user.id, payout)
        self.stop()
        await it.response.edit_message(embed=self.render(True, note), view=self)

    @discord.ui.button(label="Pedir carta", style=discord.ButtonStyle.primary)
    async def hit(self, it, _):
        if it.user.id != self.user.id:
            return await it.response.send_message("Esse jogo não é seu.", ephemeral=True)
        self.me.append(self.deck.pop())
        v = hand_value(self.me)
        if v > 21:
            return await self.finish(it, f"Estourou! Você perdeu {self.bet}.", 0)
        if v == 21:
            return await self.stand.callback(it)
        await it.response.edit_message(embed=self.render(), view=self)

    @discord.ui.button(label="Parar", style=discord.ButtonStyle.success)
    async def stand(self, it, _):
        if it.user.id != self.user.id:
            return await it.response.send_message("Esse jogo não é seu.", ephemeral=True)
        while hand_value(self.bot) < 17:
            self.bot.append(self.deck.pop())
        m, b = hand_value(self.me), hand_value(self.bot)
        if b > 21 or m > b:
            await self.finish(it, f"Você ganhou {self.bet}!", self.bet * 2)
        elif m == b:
            await self.finish(it, "Empate. Aposta devolvida.", self.bet)
        else:
            await self.finish(it, f"A Flora ganhou. Você perdeu {self.bet}.", 0)

    async def on_timeout(self):
        if not self.done:
            self.db.add_bal(self.user.id, self.bet)


class C4View(discord.ui.View):
    def __init__(self, p1, p2, bet, db) -> None:
        super().__init__(timeout=300)
        self.p, self.bet, self.db = [p1, p2], bet, db
        self.g = [[0] * 7 for _ in range(6)]
        self.turn = 0
        self.msg = None
        for c in range(7):
            b = discord.ui.Button(label=str(c + 1), style=discord.ButtonStyle.secondary, row=c // 4)
            b.callback = self._mk(c)
            self.add_item(b)

    def board(self):
        sym = ["⚫", "🔴", "🟡"]
        return "\n".join("".join(sym[x] for x in row) for row in self.g) + "\n1️⃣2️⃣3️⃣4️⃣5️⃣6️⃣7️⃣"

    def head(self):
        return f"**Ligue 4** — {self.p[0].mention} 🔴 vs {self.p[1].mention} 🟡\nVez de {self.p[self.turn].mention}\n{self.board()}"

    def _mk(self, col):
        async def cb(it):
            if it.user.id != self.p[self.turn].id:
                return await it.response.send_message("Não é a sua vez.", ephemeral=True)
            for r in range(5, -1, -1):
                if not self.g[r][col]:
                    self.g[r][col] = self.turn + 1
                    break
            else:
                return await it.response.send_message("Coluna cheia.", ephemeral=True)
            w = c4_winner(self.g)
            if w == 0:
                self.turn ^= 1
                return await it.response.edit_message(content=self.head(), view=self)
            for c in self.children:
                c.disabled = True
            self.stop()
            if w == -1:
                for p in self.p:
                    self.db.add_bal(p.id, self.bet)
                return await it.response.edit_message(content=f"**Empate!**\n{self.board()}", view=self)
            win = self.p[w - 1]
            if self.bet:
                self.db.add_bal(win.id, self.bet * 2)
            await it.response.edit_message(content=f"🏆 {win.mention} ganhou!" + (f" **{money(self.bet * 2)}**" if self.bet else "") + f"\n{self.board()}", view=self)
        return cb

    async def on_timeout(self):
        for p in self.p:
            self.db.add_bal(p.id, self.bet)
        try:
            await self.msg.edit(content="⌛ Tempo esgotado. Apostas devolvidas.", view=None)
        except Exception:  # noqa: BLE001
            pass


class QuizView(discord.ui.View):
    def __init__(self, options, correct, prize, db) -> None:
        super().__init__(timeout=25)
        self.correct, self.prize, self.db, self.winner, self.wrong, self.msg = correct, prize, db, None, set(), None
        for i, o in enumerate(options):
            b = discord.ui.Button(label=o[:78], style=discord.ButtonStyle.secondary, custom_id=f"q{i}")
            b.callback = self._mk(i)
            self.add_item(b)

    def _mk(self, i):
        async def cb(it):
            if self.winner or it.user.id in self.wrong:
                return await it.response.send_message("Você já respondeu ou alguém já acertou.", ephemeral=True)
            if i == self.correct:
                self.winner = it.user
                self.db.add_bal(it.user.id, self.prize)
                for j, c in enumerate(self.children):
                    c.disabled = True
                    c.style = discord.ButtonStyle.success if j == self.correct else discord.ButtonStyle.secondary
                self.stop()
                await it.response.edit_message(content=f"✅ {it.user.mention} acertou e ganhou **{money(self.prize)}**!", view=self)
            else:
                self.wrong.add(it.user.id)
                await it.response.send_message("Errou! Você não pode tentar de novo nesta rodada.", ephemeral=True)
        return cb

    async def on_timeout(self):
        for j, c in enumerate(self.children):
            c.disabled = True
            if j == self.correct:
                c.style = discord.ButtonStyle.success
        if not self.winner:
            try:
                await self.msg.edit(content="⌛ Ninguém acertou. A resposta certa está em verde.", view=self)
            except Exception:  # noqa: BLE001
                pass


# ======================================================================= comandos
class Games(Cog):
    cat = "games"

    def __init__(self, bot) -> None:
        super().__init__(bot)
        self.forca: dict[int, dict] = {}
        self.guess: dict[int, dict] = {}

    async def _bet(self, ctx, aposta: int) -> bool:
        if aposta < 0:
            await ctx.send("Aposta inválida.")
            return False
        if aposta and not self.db.take(ctx.author.id, aposta):
            await ctx.send("Você não tem dinheiro para essa aposta. Veja `/saldo`.")
            return False
        return True

    # ------------------------------------------------------------ velha
    @commands.hybrid_command(name="velha", aliases=["ttt", "jogodavelha"], description="Jogo da velha contra alguém (ou contra a Flora)")
    @commands.guild_only()
    async def velha(self, ctx, oponente: discord.Member = None, aposta: int = 0):
        me = ctx.guild.me
        opp = oponente or me
        if opp.id == ctx.author.id or (opp.bot and opp.id != me.id):
            return await ctx.send("Escolha outra pessoa ou jogue contra mim.")
        if not await self._bet(ctx, aposta):
            return
        if not opp.bot:
            v = AcceptView(opp)
            m = await ctx.send(f"{opp.mention}, {ctx.author.mention} te desafiou para o jogo da velha" + (f" valendo {money(aposta)}" if aposta else "") + "!", view=v)
            await v.wait()
            await m.edit(view=None)
            if not v.ok or (aposta and not self.db.take(opp.id, aposta)):
                if aposta:
                    self.db.add_bal(ctx.author.id, aposta)
                return await ctx.send("Desafio cancelado (recusado, sem resposta ou sem dinheiro).")
        elif aposta:
            self.db.add_bal(ctx.author.id, aposta)      # contra a Flora é sem aposta (ela é imbatível)
            aposta = 0
        game = TTTView(ctx.author, opp, aposta, self.db, vs_bot=opp.bot)
        game.msg = await ctx.send(game.text(), view=game)

    # ------------------------------------------------------------ ligue 4
    @commands.hybrid_command(name="ligue4", aliases=["conectar4", "connect4", "c4"], description="Ligue 4 contra um amigo")
    @commands.guild_only()
    async def ligue4(self, ctx, oponente: discord.Member, aposta: int = 0):
        if oponente.bot or oponente.id == ctx.author.id:
            return await ctx.send("Escolha um amigo de verdade.")
        if not await self._bet(ctx, aposta):
            return
        v = AcceptView(oponente)
        m = await ctx.send(f"{oponente.mention}, {ctx.author.mention} te desafiou para o Ligue 4" + (f" valendo {money(aposta)}" if aposta else "") + "!", view=v)
        await v.wait()
        await m.edit(view=None)
        if not v.ok or (aposta and not self.db.take(oponente.id, aposta)):
            if aposta:
                self.db.add_bal(ctx.author.id, aposta)
            return await ctx.send("Desafio cancelado.")
        g = C4View(ctx.author, oponente, aposta, self.db)
        g.msg = await ctx.send(g.head(), view=g)

    # ------------------------------------------------------------ forca
    @commands.hybrid_command(name="forca", aliases=["hangman"], description="Forca: todo mundo digita uma letra no chat")
    @commands.guild_only()
    async def forca_cmd(self, ctx, tema: str = ""):
        if ctx.channel.id in self.forca:
            return await ctx.send("Já tem uma forca rolando neste canal.")
        cat = next((k for k in WORDS if norm(tema) == k), random.choice(list(WORDS)))
        word = random.choice(WORDS[cat])
        self.forca[ctx.channel.id] = {"word": word, "hit": set(), "miss": set(), "cat": cat}
        await ctx.send(embed=self._forca_embed(self.forca[ctx.channel.id]))
        await ctx.send("Digitem **uma letra** por mensagem (ou a palavra toda para arriscar).", delete_after=20)

    @staticmethod
    def _forca_embed(g, end=""):
        shown = " ".join(c.upper() if (c in g["hit"] or not c.isalpha()) else "_" for c in g["word"])
        stages = ["😀", "🙂", "😐", "😟", "😨", "😱", "💀"]
        e = emb("🔤 Forca", f"Tema: **{g['cat']}**\n\n`{shown}`\n\nErros ({len(g['miss'])}/6): {' '.join(sorted(x.upper() for x in g['miss'])) or '—'}  {stages[len(g['miss'])]}", VIOLET)
        if end:
            e.set_footer(text=end)
        return e

    @commands.Cog.listener()
    async def on_message(self, m):
        if m.author.bot or not m.guild:
            return
        g = self.forca.get(m.channel.id)
        t = norm(m.content.strip())
        if g and t.isalpha() and len(t) >= 1 and not m.content.startswith(("/", "!")):
            word = norm(g["word"])
            if len(t) == 1:
                if t in g["hit"] or t in g["miss"]:
                    return
                (g["hit"] if t in word else g["miss"]).add(t)
            elif len(t) == len(word.replace("-", "")):
                if t == word.replace("-", ""):
                    g["hit"] |= set(word)
                else:
                    g["miss"].add("?" + str(len(g["miss"])))
            else:
                return
            won = all((c in g["hit"]) or not c.isalpha() for c in word)
            if won:
                prize = 150 + 30 * (6 - len(g["miss"]))
                self.db.add_bal(m.author.id, prize)
                del self.forca[m.channel.id]
                return await m.channel.send(embed=self._forca_embed(g, f"{m.author.display_name} acertou e ganhou {prize}!"))
            if len(g["miss"]) >= 6:
                del self.forca[m.channel.id]
                return await m.channel.send(embed=self._forca_embed(g, f"Perdeu! Era: {g['word']}"))
            await m.channel.send(embed=self._forca_embed(g))
        # adivinha o número
        gs = self.guess.get(m.channel.id)
        if gs and m.content.strip().isdigit():
            n = int(m.content.strip())
            gs["tries"] += 1
            if n == gs["n"]:
                prize = max(50, 400 - gs["tries"] * 20)
                self.db.add_bal(m.author.id, prize)
                del self.guess[m.channel.id]
                await m.channel.send(f"🎯 {m.author.mention} acertou o número **{n}** em {gs['tries']} palpites e ganhou **{money(prize)}**!")
            else:
                await m.add_reaction("⬆️" if n < gs["n"] else "⬇️")

    @commands.hybrid_command(name="adivinha", aliases=["guess", "numero"], description="Adivinhe o número de 1 a 100 (digitem no chat)")
    @commands.guild_only()
    async def adivinha(self, ctx):
        if ctx.channel.id in self.guess:
            return await ctx.send("Já tem um jogo rolando aqui.")
        self.guess[ctx.channel.id] = {"n": random.randint(1, 100), "tries": 0}
        await ctx.send("🔢 Pensei num número de **1 a 100**. Digitem palpites! ⬆️ = é maior, ⬇️ = é menor.")
        await asyncio.sleep(180)
        if self.guess.pop(ctx.channel.id, None):
            await ctx.send("⌛ Ninguém acertou a tempo.")

    # ------------------------------------------------------------ quiz
    @commands.hybrid_command(name="quiz", aliases=["trivia"], description="Pergunta de conhecimentos gerais valendo dinheiro")
    async def quiz(self, ctx):
        q, opts = random.choice(QUIZ)
        right = opts[0]
        random.shuffle(opts)
        v = QuizView(opts, opts.index(right), 120, self.db)
        v.msg = await ctx.send(f"🧠 **{q}**\nValendo **{money(120)}** para quem acertar primeiro!", view=v)

    @commands.hybrid_command(name="quizia", aliases=["quizai"], description="A Flora inventa uma pergunta sobre o tema que você quiser")
    async def quizia(self, ctx, *, tema: str):
        await ctx.defer()
        raw = await self.ask_llm(f"Crie 1 pergunta de múltipla escolha em português do Brasil sobre: {tema[:80]}. "
                                 'Responda SOMENTE JSON: {"pergunta":"...","opcoes":["certa","errada","errada","errada"]} (a primeira opção é a correta).', max_tokens=250)
        m = re.search(r"\{.*\}", raw, re.S)
        try:
            d = json.loads(m.group(0))
            q, opts = str(d["pergunta"]), [str(o) for o in d["opcoes"]][:4]
            assert len(opts) == 4
        except Exception:  # noqa: BLE001
            return await ctx.send("A IA não conseguiu montar a pergunta. Tente outro tema.")
        right = opts[0]
        random.shuffle(opts)
        v = QuizView(opts, opts.index(right), 150, self.db)
        v.msg = await ctx.send(f"🧠 **{q}**\n(tema: {tema[:40]}) — valendo **{money(150)}**", view=v)

    # ------------------------------------------------------------ pedra papel tesoura
    @commands.hybrid_command(name="ppt", aliases=["jokenpo", "rps"], description="Pedra, papel ou tesoura contra a Flora")
    async def ppt(self, ctx, escolha: str, aposta: int = 0):
        opts = {"pedra": "🪨", "papel": "📄", "tesoura": "✂️"}
        e = norm(escolha)
        if e not in opts:
            return await ctx.send("Escolha: pedra, papel ou tesoura.")
        if not await self._bet(ctx, aposta):
            return
        b = random.choice(list(opts))
        win = {("pedra", "tesoura"), ("papel", "pedra"), ("tesoura", "papel")}
        if e == b:
            self.db.add_bal(ctx.author.id, aposta)
            res = "Empate!"
        elif (e, b) in win:
            self.db.add_bal(ctx.author.id, aposta * 2)
            res = "Você ganhou! 🎉" + (f" +{money(aposta)}" if aposta else "")
        else:
            res = "Eu ganhei! 😎" + (f" Você perdeu {money(aposta)}." if aposta else "")
        await ctx.send(f"Você: {opts[e]} × Flora: {opts[b]}\n**{res}**")

    # ------------------------------------------------------------ cassino
    @commands.hybrid_command(name="slots", aliases=["caca", "caça-niquel"], description="Caça-níquel")
    async def slots(self, ctx, aposta: int = 50):
        if aposta < 10 or not await self._bet(ctx, aposta):
            return await ctx.send("Aposta mínima: 10.") if aposta < 10 else None
        r = [random.choice(SLOT) for _ in range(3)]
        if r[0] == r[1] == r[2]:
            mult, txt = (10 if r[0] == "7️⃣" else 5 if r[0] == "💎" else 3), "JACKPOT!"
        elif len(set(r)) == 2:
            mult, txt = 1.5, "Quase! Dois iguais."
        else:
            mult, txt = 0, "Não foi dessa vez."
        gain = int(aposta * mult)
        if gain:
            self.db.add_bal(ctx.author.id, gain)
        await ctx.send(embed=emb("🎰 Caça-níquel", f"**[ {' | '.join(r)} ]**\n{txt} " + (f"Você ganhou **{money(gain)}**!" if gain else f"Perdeu {money(aposta)}."), GREEN if gain else RED))

    @commands.hybrid_command(name="coinflip", aliases=["moeda", "caraoucoroa"], description="Cara ou coroa apostando")
    async def coinflip(self, ctx, lado: str, aposta: int = 0):
        lado = norm(lado)
        if lado not in ("cara", "coroa"):
            return await ctx.send("Escolha cara ou coroa.")
        if not await self._bet(ctx, aposta):
            return
        r = random.choice(["cara", "coroa"])
        if r == lado:
            self.db.add_bal(ctx.author.id, aposta * 2)
        await ctx.send(f"🪙 Deu **{r}**! " + ("Você ganhou!" + (f" +{money(aposta)}" if aposta else "") if r == lado else "Você perdeu." + (f" -{money(aposta)}" if aposta else "")))

    @commands.hybrid_command(name="blackjack", aliases=["bj", "21"], description="Blackjack contra a Flora")
    async def blackjack(self, ctx, aposta: int = 50):
        if aposta < 10 or not await self._bet(ctx, aposta):
            return await ctx.send("Aposta mínima: 10.") if aposta < 10 else None
        v = BJView(ctx.author, aposta, self.db)
        if hand_value(v.me) == 21:
            self.db.add_bal(ctx.author.id, int(aposta * 2.5))
            return await ctx.send(embed=v.render(True, f"BLACKJACK! Você ganhou {int(aposta * 1.5)}."))
        v.msg = await ctx.send(embed=v.render(), view=v)

    @commands.hybrid_command(name="roleta", aliases=["roulette"], description="Roleta: aposte em vermelho, preto ou verde (14x)")
    async def roleta(self, ctx, cor: str, aposta: int = 50):
        cor = norm(cor)
        if cor not in ("vermelho", "preto", "verde") or aposta < 10:
            return await ctx.send("Use: vermelho, preto ou verde, aposta mínima 10.")
        if not await self._bet(ctx, aposta):
            return
        n = random.randint(0, 36)
        res = "verde" if n == 0 else "vermelho" if n in {1, 3, 5, 7, 9, 12, 14, 16, 18, 19, 21, 23, 25, 27, 30, 32, 34, 36} else "preto"
        emoji = {"verde": "🟢", "vermelho": "🔴", "preto": "⚫"}[res]
        if res == cor:
            gain = aposta * (14 if cor == "verde" else 2)
            self.db.add_bal(ctx.author.id, gain)
            await ctx.send(f"{emoji} Caiu **{n}** ({res}). Você ganhou **{money(gain)}**!")
        else:
            await ctx.send(f"{emoji} Caiu **{n}** ({res}). Você perdeu {money(aposta)}.")

    @commands.hybrid_command(name="dado", aliases=["roll", "d20"], description="Rola dados (ex.: 2d6)")
    async def dado(self, ctx, dados: str = "1d6"):
        m = re.match(r"^(\d{1,2})d(\d{1,4})$", dados.lower())
        if not m:
            return await ctx.send("Use o formato 2d6.")
        n, s = int(m.group(1)), int(m.group(2))
        rolls = [random.randint(1, max(2, s)) for _ in range(n)]
        await ctx.send(f"🎲 {dados}: {', '.join(map(str, rolls))} = **{sum(rolls)}**")


async def setup(bot):
    await bot.add_cog(Games(bot))
