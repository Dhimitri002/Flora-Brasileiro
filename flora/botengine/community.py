"""Comunidade: boas-vindas, autocargo, painel de cargos, enquetes, sorteios, tickets, starboard, lembretes, AFK, tags, sugestões, aniversários."""
from __future__ import annotations

import asyncio
import datetime as dt
import random
import re
import time
from zoneinfo import ZoneInfo

import discord
from discord.ext import commands, tasks

from ..config import cfg, get_tz
from .common import GOLD, GREEN, PINK, RED, VIOLET, Cog, emb, fmt_dur, parse_dur

NUMS = ["1️⃣", "2️⃣", "3️⃣", "4️⃣", "5️⃣", "6️⃣", "7️⃣", "8️⃣", "9️⃣", "🔟"]


def _btn_view(*buttons: discord.ui.Button) -> discord.ui.View:
    v = discord.ui.View(timeout=None)       # sem callback: quem trata é o on_interaction (funciona mesmo depois de reiniciar)
    for b in buttons:
        v.add_item(b)
    return v


def fill(tpl: str, member: discord.Member) -> str:
    return (tpl.replace("{user}", member.mention).replace("{nome}", member.display_name)
            .replace("{server}", member.guild.name).replace("{count}", str(member.guild.member_count)))


class Community(Cog):
    cat = "community"

    def __init__(self, bot) -> None:
        super().__init__(bot)
        self.tick.start()

    def cog_unload(self):
        self.tick.cancel()

    # ============================================================ boas-vindas
    @commands.hybrid_command(name="boasvindas", aliases=["welcome"], description="Define o canal e a mensagem de boas-vindas ({user} {server} {count})")
    @commands.guild_only()
    @commands.has_permissions(manage_guild=True)
    async def boasvindas(self, ctx, canal: discord.TextChannel, *, mensagem: str = "Bem-vindo(a), {user}! Você é o membro nº {count} de {server} 🌸"):
        self.db.cset(ctx.guild.id, "welcome", {"channel": canal.id, "text": mensagem[:500]})
        await ctx.send(f"Boas-vindas em {canal.mention}. Prévia:\n{fill(mensagem, ctx.author)}")

    @commands.hybrid_command(with_app_command=False, name="despedida", aliases=["goodbye"], description="Define a mensagem de despedida")
    @commands.guild_only()
    @commands.has_permissions(manage_guild=True)
    async def despedida(self, ctx, canal: discord.TextChannel, *, mensagem: str = "{nome} saiu do servidor. Até mais! 👋"):
        self.db.cset(ctx.guild.id, "goodbye", {"channel": canal.id, "text": mensagem[:500]})
        await ctx.send(f"Despedida em {canal.mention}.")

    @commands.hybrid_command(with_app_command=False, name="autocargo", aliases=["autorole"], description="Cargo dado automaticamente a quem entra (sem cargo = desliga)")
    @commands.guild_only()
    @commands.has_permissions(manage_roles=True)
    async def autocargo(self, ctx, cargo: discord.Role = None):
        if cargo:
            self.db.cset(ctx.guild.id, "autorole", cargo.id)
            await ctx.send(f"Quem entrar recebe {cargo.mention}.")
        else:
            self.db.cdel(ctx.guild.id, "autorole")
            await ctx.send("Autocargo desligado.")

    @commands.Cog.listener()
    async def on_member_join(self, m):
        if m.bot:
            return
        w = self.db.cget(m.guild.id, "welcome")
        if w and (ch := m.guild.get_channel(w["channel"])):
            try:
                await ch.send(fill(w["text"], m))
            except Exception:  # noqa: BLE001
                pass
        rid = self.db.cget(m.guild.id, "autorole")
        if rid and (r := m.guild.get_role(rid)):
            try:
                await m.add_roles(r, reason="autocargo")
            except Exception:  # noqa: BLE001
                pass

    @commands.Cog.listener()
    async def on_member_remove(self, m):
        w = self.db.cget(m.guild.id, "goodbye")
        if w and (ch := m.guild.get_channel(w["channel"])):
            try:
                await ch.send(fill(w["text"], m))
            except Exception:  # noqa: BLE001
                pass

    # ============================================================ painel de cargos
    @commands.hybrid_command(name="painelcargos", aliases=["rolepanel"], description="Cria um painel de botões para a pessoa pegar/tirar cargos")
    @commands.guild_only()
    @commands.has_permissions(manage_roles=True)
    async def painelcargos(self, ctx, titulo: str, cargo1: discord.Role, cargo2: discord.Role = None, cargo3: discord.Role = None,
                           cargo4: discord.Role = None, cargo5: discord.Role = None):
        roles = [r for r in (cargo1, cargo2, cargo3, cargo4, cargo5) if r]
        if any(r >= ctx.guild.me.top_role or r.managed for r in roles):
            return await ctx.send("Algum desses cargos está acima do meu (ou é de bot). Suba o meu cargo.")
        v = _btn_view(*[discord.ui.Button(label=r.name[:60], custom_id=f"rr:{r.id}", style=discord.ButtonStyle.primary) for r in roles])
        await ctx.channel.send(embed=emb(titulo, "Clique para pegar ou tirar o cargo:", VIOLET), view=v)
        if ctx.interaction:
            await ctx.send("Painel criado.", ephemeral=True)

    # ============================================================ enquete
    @commands.hybrid_command(name="enquete", aliases=["poll", "votacao"], description="Cria uma votação. Opções separadas por |")
    @commands.guild_only()
    async def enquete(self, ctx, pergunta: str, *, opcoes: str = "Sim | Não"):
        ops = [o.strip() for o in opcoes.split("|") if o.strip()][:10]
        if len(ops) < 2:
            return await ctx.send("Dê pelo menos 2 opções separadas por |.")
        e = emb("📊 " + pergunta[:200], "\n".join(f"{NUMS[i]} {o}" for i, o in enumerate(ops)), VIOLET, footer=f"por {ctx.author.display_name}")
        m = await ctx.send(embed=e)
        if ctx.interaction:
            m = await ctx.interaction.original_response()
        for i in range(len(ops)):
            await m.add_reaction(NUMS[i])

    # ============================================================ sorteio
    @commands.hybrid_command(name="sorteio", aliases=["giveaway", "gw"], description="Faz um sorteio. Ex.: /sorteio 1h Nitro")
    @commands.guild_only()
    @commands.has_permissions(manage_guild=True)
    async def sorteio(self, ctx, duracao: str, premio: str, vencedores: int = 1):
        s = parse_dur(duracao)
        if s < 10 or s > 30 * 86400:
            return await ctx.send("Duração inválida. Ex.: 30m, 2h, 1d (máx. 30d).")
        end = time.time() + s
        cur = self.db.q("INSERT INTO giveaways(guild,channel,message,prize,end_ts,winners) VALUES(?,?,0,?,?,?)", (ctx.guild.id, ctx.channel.id, premio[:100], end, max(1, min(10, vencedores))))
        gid = cur.lastrowid
        v = _btn_view(discord.ui.Button(label="Participar 🎉", custom_id=f"gw:{gid}", style=discord.ButtonStyle.success))
        e = emb("🎉 SORTEIO 🎉", f"**{premio}**\nTermina <t:{int(end)}:R>\nVencedores: {max(1, min(10, vencedores))}\nParticipantes: 0", GOLD)
        m = await ctx.channel.send(embed=e, view=v)
        self.db.q("UPDATE giveaways SET message=? WHERE id=?", (m.id, gid))
        self.db.cset(ctx.guild.id, f"gw:{gid}", [])
        if ctx.interaction:
            await ctx.send("Sorteio criado.", ephemeral=True)

    async def _end_giveaway(self, g) -> None:
        self.db.q("UPDATE giveaways SET done=1 WHERE id=?", (g["id"],))
        guild = self.bot.get_guild(g["guild"])
        ch = guild.get_channel(g["channel"]) if guild else None
        if not ch:
            return
        users = self.db.cget(g["guild"], f"gw:{g['id']}", [])
        win = random.sample(users, min(len(users), g["winners"])) if users else []
        txt = ("🏆 Vencedor(es): " + ", ".join(f"<@{u}>" for u in win)) if win else "Ninguém participou 😢"
        try:
            m = await ch.fetch_message(g["message"])
            await m.edit(embed=emb("🎉 SORTEIO ENCERRADO", f"**{g['prize']}**\n{txt}", GOLD), view=None)
        except Exception:  # noqa: BLE001
            pass
        await ch.send(f"{txt}\nPrêmio: **{g['prize']}**" if win else txt)

    @commands.hybrid_command(with_app_command=False, name="sortear_agora", aliases=["gwend"], description="Encerra um sorteio já (use o ID mostrado em /sorteios)")
    @commands.guild_only()
    @commands.has_permissions(manage_guild=True)
    async def gwend(self, ctx, id: int):
        g = self.db.one("SELECT * FROM giveaways WHERE id=? AND guild=? AND done=0", (id, ctx.guild.id))
        if not g:
            return await ctx.send("Sorteio não encontrado ou já encerrado.")
        await self._end_giveaway(g)
        await ctx.send("Encerrado.")

    @commands.hybrid_command(name="sorteios", description="Lista sorteios em andamento")
    @commands.guild_only()
    async def sorteios(self, ctx):
        rows = self.db.all("SELECT * FROM giveaways WHERE guild=? AND done=0", (ctx.guild.id,))
        await ctx.send(embed=emb("Sorteios", "\n".join(f"`{r['id']}` {r['prize']} — termina <t:{int(r['end_ts'])}:R>" for r in rows) or "Nenhum.", GOLD))

    # ============================================================ tickets
    @commands.hybrid_command(name="ticketpainel", aliases=["ticket"], description="Cria o painel para abrir tickets de suporte")
    @commands.guild_only()
    @commands.has_permissions(manage_channels=True)
    async def ticketpainel(self, ctx, cargo_staff: discord.Role = None):
        if cargo_staff:
            self.db.cset(ctx.guild.id, "ticket_role", cargo_staff.id)
        v = _btn_view(discord.ui.Button(label="Abrir ticket 🎫", custom_id="tk:open", style=discord.ButtonStyle.primary))
        await ctx.channel.send(embed=emb("🎫 Suporte", "Clique no botão para abrir um canal privado com a equipe.", VIOLET), view=v)
        if ctx.interaction:
            await ctx.send("Painel criado.", ephemeral=True)

    # ============================================================ starboard
    @commands.hybrid_command(name="starboard", description="Canal onde mensagens com 3+ ⭐ ficam em destaque")
    @commands.guild_only()
    @commands.has_permissions(manage_guild=True)
    async def starboard(self, ctx, canal: discord.TextChannel, minimo: int = 3):
        self.db.cset(ctx.guild.id, "starboard", {"channel": canal.id, "min": max(1, minimo)})
        await ctx.send(f"Starboard em {canal.mention} (mínimo {max(1, minimo)} ⭐).")

    @commands.Cog.listener()
    async def on_raw_reaction_add(self, p):
        if not p.guild_id or str(p.emoji) != "⭐":
            return
        sb = self.db.cget(p.guild_id, "starboard")
        if not sb:
            return
        ch = self.bot.get_channel(p.channel_id)
        if not ch or ch.id == sb["channel"]:
            return
        try:
            m = await ch.fetch_message(p.message_id)
        except Exception:  # noqa: BLE001
            return
        r = discord.utils.get(m.reactions, emoji="⭐")
        if not r or r.count < sb["min"] or self.db.one("SELECT 1 FROM stars WHERE guild=? AND message=?", (p.guild_id, m.id)):
            return
        out = self.bot.get_channel(sb["channel"])
        if not out:
            return
        e = emb("", m.content[:1500], GOLD, footer=f"⭐ {r.count} • #{ch.name}")
        e.set_author(name=m.author.display_name, icon_url=m.author.display_avatar.url)
        e.add_field(name="Ir para a mensagem", value=f"[clique aqui]({m.jump_url})")
        if m.attachments and m.attachments[0].content_type and m.attachments[0].content_type.startswith("image"):
            e.set_image(url=m.attachments[0].url)
        sent = await out.send(embed=e)
        self.db.q("INSERT INTO stars(guild,message,board_msg) VALUES(?,?,?)", (p.guild_id, m.id, sent.id))

    # ============================================================ sugestões
    @commands.hybrid_command(with_app_command=False, name="canalsugestoes", description="Define o canal de sugestões")
    @commands.guild_only()
    @commands.has_permissions(manage_guild=True)
    async def canalsugestoes(self, ctx, canal: discord.TextChannel):
        self.db.cset(ctx.guild.id, "suggest", canal.id)
        await ctx.send(f"Sugestões vão para {canal.mention}.")

    @commands.hybrid_command(name="sugestao", aliases=["sugestão", "suggest"], description="Envia uma sugestão para a equipe")
    @commands.guild_only()
    async def sugestao(self, ctx, *, texto: str):
        cid = self.db.cget(ctx.guild.id, "suggest")
        ch = ctx.guild.get_channel(cid) if cid else None
        if not ch:
            return await ctx.send("Este servidor ainda não definiu o canal de sugestões.")
        e = emb("💡 Sugestão", texto[:1800], VIOLET, footer=f"de {ctx.author.display_name}")
        m = await ch.send(embed=e)
        await m.add_reaction("✅")
        await m.add_reaction("❌")
        await ctx.send("Sugestão enviada!", ephemeral=bool(ctx.interaction))

    # ============================================================ lembretes / afk / tags
    @commands.hybrid_command(name="lembrar", aliases=["remind", "lembrete"], description="Lembra você depois de um tempo. Ex.: /lembrar 30m tirar o bolo")
    async def lembrar(self, ctx, quando: str, *, texto: str):
        s = parse_dur(quando)
        if s < 5 or s > 90 * 86400:
            return await ctx.send("Tempo inválido. Ex.: 10m, 2h, 1d.")
        self.db.q("INSERT INTO reminders(user,channel,ts,text) VALUES(?,?,?,?)", (ctx.author.id, ctx.channel.id, time.time() + s, texto[:300]))
        await ctx.send(f"⏰ Combinado! Aviso você em {fmt_dur(s)}.")

    @commands.hybrid_command(name="afk", description="Marca que você está ausente; aviso quem te mencionar")
    async def afk(self, ctx, *, motivo: str = "ausente"):
        self.db.set_field(ctx.author.id, "afk", motivo[:100])
        await ctx.send(f"💤 {ctx.author.display_name} está AFK: {motivo[:100]}")

    @commands.Cog.listener()
    async def on_message(self, m):
        if m.author.bot or not m.guild:
            return
        u = self.db.one("SELECT afk FROM eco WHERE user=?", (m.author.id,))
        if u and u["afk"] and not m.content.lower().startswith(("!afk", "/afk")):
            self.db.set_field(m.author.id, "afk", "")
            await m.channel.send(f"👋 Bem-vindo(a) de volta, {m.author.mention}! Tirei seu AFK.", delete_after=8)
        for x in m.mentions[:3]:
            r = self.db.one("SELECT afk FROM eco WHERE user=?", (x.id,))
            if r and r["afk"] and x.id != m.author.id:
                await m.channel.send(f"💤 {x.display_name} está AFK: {r['afk']}", delete_after=10)

    @commands.hybrid_group(name="tag", aliases=["t"], description="Respostas salvas do servidor", fallback="ver", invoke_without_command=True)
    @commands.guild_only()
    async def tag(self, ctx, nome: str):
        r = self.db.one("SELECT * FROM tags WHERE guild=? AND name=?", (ctx.guild.id, nome.lower()))
        if not r:
            return await ctx.send("Essa tag não existe. Veja `/tag lista`.")
        self.db.q("UPDATE tags SET uses=uses+1 WHERE guild=? AND name=?", (ctx.guild.id, nome.lower()))
        await ctx.send(discord.utils.escape_mentions(r["content"]))

    @tag.command(name="criar", description="Cria uma tag")
    @commands.guild_only()
    @commands.has_permissions(manage_messages=True)
    async def tag_add(self, ctx, nome: str, *, conteudo: str):
        self.db.q("INSERT OR REPLACE INTO tags(guild,name,content,author) VALUES(?,?,?,?)", (ctx.guild.id, nome.lower()[:30], conteudo[:1800], ctx.author.id))
        await ctx.send(f"Tag **{nome.lower()}** salva.")

    @tag.command(name="apagar", description="Apaga uma tag")
    @commands.guild_only()
    @commands.has_permissions(manage_messages=True)
    async def tag_del(self, ctx, nome: str):
        self.db.q("DELETE FROM tags WHERE guild=? AND name=?", (ctx.guild.id, nome.lower()))
        await ctx.send("Apagada.")

    @tag.command(name="lista", description="Lista as tags")
    @commands.guild_only()
    async def tag_list(self, ctx):
        rows = self.db.all("SELECT name FROM tags WHERE guild=? ORDER BY name", (ctx.guild.id,))
        await ctx.send(embed=emb("Tags", ", ".join(r["name"] for r in rows) or "Nenhuma ainda.", VIOLET))

    # ============================================================ botões (cargos, sorteio, ticket)
    @commands.Cog.listener()
    async def on_interaction(self, it: discord.Interaction):
        cid = (it.data or {}).get("custom_id", "") if it.type == discord.InteractionType.component else ""
        if not cid or not it.guild:
            return
        try:
            if cid.startswith("rr:"):
                role = it.guild.get_role(int(cid[3:]))
                if not role:
                    return await it.response.send_message("Esse cargo não existe mais.", ephemeral=True)
                if role in it.user.roles:
                    await it.user.remove_roles(role)
                    await it.response.send_message(f"Tirei o cargo **{role.name}**.", ephemeral=True)
                else:
                    await it.user.add_roles(role)
                    await it.response.send_message(f"Você ganhou o cargo **{role.name}**!", ephemeral=True)
            elif cid.startswith("gw:"):
                gid = int(cid[3:])
                g = self.db.one("SELECT * FROM giveaways WHERE id=? AND done=0", (gid,))
                if not g:
                    return await it.response.send_message("Esse sorteio já acabou.", ephemeral=True)
                users = self.db.cget(it.guild.id, f"gw:{gid}", [])
                if it.user.id in users:
                    return await it.response.send_message("Você já está participando.", ephemeral=True)
                users.append(it.user.id)
                self.db.cset(it.guild.id, f"gw:{gid}", users)
                e = it.message.embeds[0]
                e.description = re.sub(r"Participantes: \d+", f"Participantes: {len(users)}", e.description or "")
                await it.response.edit_message(embed=e)
                await it.followup.send("Você entrou no sorteio! 🍀", ephemeral=True)
            elif cid == "tk:open":
                name = f"ticket-{re.sub(r'[^a-z0-9]', '', it.user.name.lower())[:20] or it.user.id}"
                if discord.utils.get(it.guild.text_channels, name=name):
                    return await it.response.send_message("Você já tem um ticket aberto.", ephemeral=True)
                ow = {it.guild.default_role: discord.PermissionOverwrite(view_channel=False),
                      it.user: discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True),
                      it.guild.me: discord.PermissionOverwrite(view_channel=True, send_messages=True, manage_channels=True)}
                rid = self.db.cget(it.guild.id, "ticket_role")
                if rid and (r := it.guild.get_role(rid)):
                    ow[r] = discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True)
                ch = await it.guild.create_text_channel(name, overwrites=ow, category=it.channel.category, reason="ticket")
                v = _btn_view(discord.ui.Button(label="Fechar ticket 🔒", custom_id="tk:close", style=discord.ButtonStyle.danger))
                await ch.send(f"{it.user.mention} a equipe já vem te atender. Descreva o problema.", view=v)
                await it.response.send_message(f"Ticket criado: {ch.mention}", ephemeral=True)
            elif cid == "tk:close":
                rid = self.db.cget(it.guild.id, "ticket_role")
                staff = it.user.guild_permissions.manage_channels or (rid and any(r.id == rid for r in it.user.roles))
                if not (staff or it.channel.name.startswith("ticket-")):
                    return await it.response.send_message("Sem permissão.", ephemeral=True)
                await it.response.send_message("Fechando em 5 segundos…")
                await asyncio.sleep(5)
                await it.channel.delete(reason="ticket fechado")
        except discord.Forbidden:
            if not it.response.is_done():
                await it.response.send_message("Eu não tenho permissão para fazer isso (veja o meu cargo).", ephemeral=True)
        except Exception as e:  # noqa: BLE001
            self.bot.flora.bus.emit("log", level="warn", text=f"botão {cid}: {e}")

    # ============================================================ relógio interno
    @tasks.loop(seconds=20)
    async def tick(self):
        now = time.time()
        for r in self.db.all("SELECT * FROM reminders WHERE ts<=?", (now,)):
            self.db.q("DELETE FROM reminders WHERE id=?", (r["id"],))
            ch = self.bot.get_channel(r["channel"])
            try:
                await (ch or await self.bot.fetch_user(r["user"])).send(f"⏰ <@{r['user']}> lembrete: **{r['text']}**")
            except Exception:  # noqa: BLE001
                pass
        for g in self.db.all("SELECT * FROM giveaways WHERE done=0 AND end_ts<=?", (now,)):
            await self._end_giveaway(g)
        await self._birthdays()

    async def _birthdays(self):
        tz = get_tz()
        now = dt.datetime.now(tz)
        key = now.strftime("%Y-%m-%d")
        if now.hour < 8:
            return
        today = f"{now.day}/{now.month}"
        for g in self.bot.guilds:
            if self.db.cget(g.id, "bday_done") == key:
                continue
            self.db.cset(g.id, "bday_done", key)
            w = self.db.cget(g.id, "welcome")
            ch = g.get_channel(w["channel"]) if w else g.system_channel
            if not ch:
                continue
            for m in g.members:
                u = self.db.one("SELECT birthday FROM eco WHERE user=?", (m.id,))
                if u and u["birthday"] and u["birthday"].lstrip("0").replace("/0", "/") == today:
                    try:
                        await ch.send(f"🎂 Hoje é aniversário de {m.mention}! Parabéns! 🎉")
                    except Exception:  # noqa: BLE001
                        pass

    @tick.before_loop
    async def _wait(self):
        await self.bot.wait_until_ready()


async def setup(bot):
    await bot.add_cog(Community(bot))
