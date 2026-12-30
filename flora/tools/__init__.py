from . import coder, google_tools, media, pc, skills, skills2, skills3, smarthome, web


def register_all(reg) -> None:
    pc.register(reg)
    web.register(reg)
    google_tools.register(reg)
    media.register(reg)
    skills.register(reg)
    skills2.register(reg)
    skills3.register(reg)
    smarthome.register(reg)
    from . import vtuber_tools
    vtuber_tools.register(reg)
    from ..engines import people
    people.register_tools(reg)
    reg.register("find_tools", "procura ferramentas disponíveis (inclusive dos servidores MCP) por assunto", {"query": "o que quer fazer"}, group="geral")(
        lambda query: reg.find(query))
    coder.register(reg)
    from . import discord_tools
    discord_tools.register(reg)
