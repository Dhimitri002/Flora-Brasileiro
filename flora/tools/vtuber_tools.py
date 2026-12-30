"""Ferramentas do corpo de VTuber (VTube Studio)."""
from __future__ import annotations


def register(reg) -> None:
    app = reg.app

    async def vtuber_animate(name: str) -> str:
        vt = app.vtuber
        if not vt.authed:
            return "O corpo de VTuber não está conectado. Abra o VTube Studio e ligue em Modelo VTuber."
        return f"Fiz a animação '{await vt.animate(name)}'."

    async def vtuber_expression(name: str) -> str:
        vt = app.vtuber
        if not vt.authed:
            return "O corpo de VTuber não está conectado."
        return f"Expressão: {await vt.set_expression(name, force=True)}."

    def vtuber_place(corner: str = "direita baixo") -> str:
        c = app.vtuber
        from ..config import cfg
        msg = c.place(corner, int(cfg.get("vtuber.win_w", 420)), int(cfg.get("vtuber.win_h", 640)), 12, bool(cfg.get("vtuber.topmost", True)))
        cfg.set("vtuber.corner", corner)
        return msg

    def vtuber_open() -> str:
        return app.vtuber.launch()

    reg.register("vtuber_animate", "faz o corpo de VTuber executar uma animação (acenar, negar, dançar, rir, inclinar, timida, surpresa, bocejar ou uma sua)",
                 {"name": "nome da animação"}, group="vtuber")(vtuber_animate)
    reg.register("vtuber_expression", "muda a expressão do corpo de VTuber (feliz, raiva, amor, triste, surpresa, curiosa, sono, timida, rindo, normal)",
                 {"name": "expressão"}, group="vtuber")(vtuber_expression)
    reg.register("vtuber_place", "move a janela do corpo de VTuber para um canto da tela (esquerda/direita, cima/baixo/meio, centro)",
                 {"corner": "ex.: direita baixo"}, group="vtuber")(vtuber_place)
    reg.register("vtuber_open", "abre o VTube Studio pela Steam", {}, group="vtuber")(vtuber_open)
