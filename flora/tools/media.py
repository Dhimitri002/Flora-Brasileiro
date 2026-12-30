"""Ferramentas de visão, imagem, memória, lembretes e VRChat."""
from __future__ import annotations

import asyncio
import threading

from ..config import cfg
from ..providers import image as imagegen
from ..providers import vision


def register(reg) -> None:
    app = reg.app
    g = "visão"

    @reg.register("see_screen", "olha a tela do PC e responde sobre ela", {"question": "o que quer saber (opcional)"}, group=g, owner_only=True)
    def see_screen(question: str = "Descreva o que está na tela, com detalhes úteis.") -> str:
        img = vision.capture_screen()
        text = vision.describe(app.llm, img, question or "Descreva a tela.")
        app.brain.screen_context = text
        return text

    @reg.register("see_camera", "tira uma foto da webcam e descreve", {"question": "o que quer saber (opcional)"}, group=g, owner_only=True)
    def see_camera(question: str = "Descreva o que você vê.") -> str:
        img = vision.capture_camera()
        return vision.describe(app.llm, img, question or "Descreva a imagem.")

    @reg.register("generate_image", "gera uma ou várias imagens a partir de uma descrição (em inglês rende mais)",
                  {"prompt": "descrição detalhada", "count": "(opcional) quantidade de imagens, padrão 1"}, group=g)
    def generate_image(prompt: str, count: int = 1) -> str:
        files = imagegen.generate_many(prompt, int(count or 1))
        for f in files:
            app.bus.emit("image", file=f, url=f"/images/{f}", prompt=prompt)
        return f"{len(files)} imagem(ns) gerada(s) e mostrada(s) na interface: {', '.join(files)}"

    @reg.register("art_from_screen", "olha a tela e cria uma obra de arte inspirada no que vê", {"style": "(opcional) estilo da arte"}, group=g, owner_only=True)
    def art_from_screen(style: str = "arte digital cinematográfica") -> str:
        img = vision.capture_screen()
        scene = vision.describe(app.llm, img, "Descreva a cena em 2 frases, com cores, clima e elementos principais.")
        app.brain.screen_context = scene
        prompt = app.llm.chat([{"role": "system", "content": "Transforme a descrição numa PROMPT de geração de imagem em inglês, "
                                "uma linha, rica em detalhes visuais. Responda só a prompt."},
                               {"role": "user", "content": f"Estilo: {style}\nCena: {scene}"}], temperature=0.8, max_tokens=150)
        fname = imagegen.generate(prompt)
        app.bus.emit("image", file=fname, url=f"/images/{fname}", prompt=prompt)
        return f"Vi: {scene[:200]} | Criei a imagem {fname} (prompt: {prompt[:150]})"

    m = "memória"

    @reg.register("remember", "guarda um fato importante sobre o dono", {"key": "rótulo curto", "value": "informação"}, group=m)
    def remember(key: str, value: str) -> str:
        app.memory.set_fact(key, value)
        return "Guardado."

    @reg.register("forget", "esquece um fato guardado", {"key": "rótulo"}, group=m, owner_only=True)
    def forget(key: str) -> str:
        app.memory.delete_fact(key.strip().lower())
        return "Esquecido."

    @reg.register("set_reminder", "cria um lembrete falado depois de N minutos", {"minutes": "minutos", "text": "o que lembrar"}, group="geral", owner_only=True)
    def set_reminder(minutes: float, text: str) -> str:
        def fire() -> None:
            app.bus.emit("message", role="assistant", text=f"Lembrete: {text}", source="reminder", conv="main")
            if app.loop:
                asyncio.run_coroutine_threadsafe(app.speak(f"Lembrete: {text}"), app.loop)
        threading.Timer(float(minutes) * 60, fire).start()
        return f"Lembrete marcado para daqui {minutes} min."

    @reg.register("vrchat_chatbox", "escreve no chatbox do VRChat (OSC)", {"text": "mensagem"}, group="jogos", owner_only=True)
    def vrchat_chatbox(text: str) -> str:
        from pythonosc.udp_client import SimpleUDPClient
        SimpleUDPClient("127.0.0.1", 9000).send_message("/chatbox/input", [text[:144], True])
        return "Enviei para o chatbox do VRChat (ative o OSC no menu do jogo)."

    @reg.register("game_mode", "liga ou desliga o modo companhia de jogo", {"on": "true ou false"}, group="jogos", owner_only=True)
    def game_mode(on: bool = True) -> str:
        val = str(on).lower() in ("true", "1", "sim", "on")
        cfg.set("engines.game", val)
        return f"Modo companhia de jogo {'ligado' if val else 'desligado'}."

    _ZOOM = {"minimapa": (0.0, 0.0, 0.3, 0.35), "mapa": (0.0, 0.0, 0.3, 0.35), "vida": (0.0, 0.8, 0.4, 1.0), "chat": (0.0, 0.55, 0.4, 0.95),
             "centro": (0.25, 0.25, 0.75, 0.75), "direita": (0.6, 0.0, 1.0, 1.0), "esquerda": (0.0, 0.0, 0.4, 1.0),
             "cima": (0.0, 0.0, 1.0, 0.35), "baixo": (0.0, 0.65, 1.0, 1.0), "inventario": (0.55, 0.15, 1.0, 0.9)}

    @reg.register("game_look", "olha a tela do jogo (com zoom opcional) e responde, ex.: ler missão, vida, minimapa, chat",
                  {"question": "o que quer saber", "zoom": "(opcional) minimapa|vida|chat|centro|cima|baixo|direita|esquerda|inventario"},
                  group="jogos", owner_only=True)
    async def game_look(question: str = "O que está acontecendo?", zoom: str = "") -> str:
        z = _ZOOM.get((zoom or "").strip().lower())
        return await app.game.ask(question, zoom=z)

    @reg.register("game_diary", "mostra o diário das aventuras com cada jogo (tempo jogado e momentos marcantes)", {}, group="jogos", owner_only=True)
    def game_diary() -> str:
        d = app.game.diary()
        if not d:
            return "Ainda não joguei nada com você. Liga o modo jogo e bora!"
        out = []
        for name, e in sorted(d.items(), key=lambda kv: kv[1].get("last_played", ""), reverse=True)[:8]:
            n = "; ".join((e.get("notes") or [])[-3:])
            out.append(f"{name}: {round(e.get('minutes', 0))} min em {e.get('sessions', 0)} sessão(ões). {n}")
        return "\n".join(out)
