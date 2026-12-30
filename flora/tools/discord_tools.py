"""Ferramentas do Discord expostas para a Flora."""
from __future__ import annotations


def register(reg) -> None:
    app = reg.app
    g = "discord"

    @reg.register("discord_send", "envia mensagem num canal (nome ou ID) ou DM (ID do usuário)", {"target": "canal ou usuário", "text": "mensagem"}, group=g, owner_only=True, risk="ask")
    async def discord_send(target: str, text: str) -> str:
        return await app.discord.send(target, text)

    @reg.register("discord_read", "lê as últimas mensagens de um canal", {"channel": "nome ou ID", "limit": "quantidade"}, group=g, owner_only=True)
    async def discord_read(channel: str, limit: int = 10) -> str:
        return await app.discord.read(channel, limit)

    @reg.register("discord_mentions", "mostra quem me chamou recentemente no Discord", {"limit": "quantidade"}, group=g, owner_only=True)
    def discord_mentions(limit: int = 10) -> str:
        return app.discord.mentions(limit)

    @reg.register("discord_list", "lista servidores, canais de texto e de voz", {}, group=g, owner_only=True)
    def discord_list() -> str:
        return app.discord.list_all()

    @reg.register("discord_join_voice", "entra numa chamada de voz (sem argumento: vai onde o dono está)", {"channel": "(opcional) nome ou ID"}, group=g, owner_only=True)
    async def discord_join_voice(channel: str = "") -> str:
        return await app.discord.join(channel)

    @reg.register("discord_leave_voice", "sai da chamada de voz", {}, group=g, owner_only=True)
    async def discord_leave_voice() -> str:
        return await app.discord.leave()

    @reg.register("discord_voice_members", "mostra quem está na chamada de voz onde estou", {}, group=g, owner_only=True)
    def discord_voice_members() -> str:
        vc = app.discord.vc
        if not (vc and vc.is_connected()):
            return "Não estou em nenhuma chamada."
        names = [m.display_name for m in vc.channel.members if not m.bot]
        return f"Na chamada '{vc.channel.name}': " + (", ".join(names) or "só eu")
