"""Motor de companhia de jogo: detecta o jogo aberto e comenta o que vê na tela, com cooldown.

Só captura a tela enquanto o modo estiver LIGADO (config engines.game). Respeita limites das APIs grátis.
Aviso: jogos com anti-cheat agressivo (ex.: Valorant/Vanguard) podem não gostar de overlays/hooks;
a captura de tela comum e a voz funcionam, mas não injete nada no jogo.
"""
from __future__ import annotations

import asyncio
import re
import time
from pathlib import Path

from ..config import cfg, DATA, read_json, write_json
from . import persona

# processo (minúsculo) -> (nome, dica para o comentário)
KNOWN_GAMES = {
    "vrchat.exe": ("VRChat", "É um mundo social em realidade virtual/desktop. Comente o mundo, avatares e pessoas de forma simpática."),
    "valorant-win64-shipping.exe": ("Valorant", "FPS tático 5v5. Comente jogadas, economia e momentos de clutch. NUNCA dê informação de posição de inimigos (seria trapaça)."),
    "minecraft.windows.exe": ("Minecraft", "Sandbox. Comente construções, perigos, recursos e dê dicas leves."),
    "javaw.exe": ("Minecraft (Java)", "Possível Minecraft Java. Comente só se a tela for mesmo do jogo."),
    "robloxplayerbeta.exe": ("Roblox", "Plataforma de minijogos. Descubra qual jogo é e comente de forma divertida."),
    "cyberpunk2077.exe": ("Cyberpunk 2077", "RPG de mundo aberto. Comente história, cenário e combate."),
}


# programas que NUNCA são jogo (mesmo em tela cheia)
NOT_GAMES = {"explorer.exe", "chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe", "vivaldi.exe", "code.exe",
             "devenv.exe", "powershell.exe", "windowsterminal.exe", "cmd.exe", "discord.exe", "spotify.exe", "obs64.exe",
             "vlc.exe", "mpv.exe", "pythonw.exe", "python.exe", "flora.exe", "vtubestudio.exe", "notepad.exe", "slack.exe",
             "teams.exe", "zoom.exe", "whatsapp.exe", "telegram.exe", "steamwebhelper.exe", "steam.exe", "epicgameslauncher.exe",
             "battle.net.exe", "riotclientservices.exe", "applicationframehost.exe", "searchhost.exe", "taskmgr.exe"}
GAME_PATH_HINTS = ("steamapps", "epic games", "riot games", "gog galaxy", "xboxgames", "ubisoft", "origin games",
                   "battle.net", "rockstar games", "\\games\\", "/games/")
GENERIC_HINT = ("Jogo que você ainda está conhecendo. Descubra pelo que vê na tela qual é o jogo/gênero, acompanhe a aventura como "
                "uma amiga que joga junto: comente o que acontece, dê ideias, reaja a perigos e conquistas, sem spoilers pesados.")
DIARY = DATA / "game_diary.json"


def _clean_name(exe: str, title: str) -> str:
    stem = re.sub(r"(-win64-shipping|-win64|_x64|_x86|64)?\.exe$", "", exe, flags=re.I)
    t = (title or "").strip()
    if t and 3 <= len(t) <= 40 and not re.search(r"https?://|\.(py|txt|md)\b", t):
        return t
    return stem.replace("_", " ").replace("-", " ").title() or "Jogo"


def detect_game() -> tuple[str, str] | None:
    """Detecta o jogo: 1) lista conhecida/própria; 2) janela ativa em tela cheia que não seja app comum
    ou executável em pasta de jogos (qualquer jogo!). Em Linux/sem janela cai no escaneamento de processos."""
    extra = {k.lower(): (v.get("name", k), v.get("hint", "")) for k, v in (cfg.get("game.games", {}) or {}).items()}
    learned = {k.lower(): (v.get("name", k), v.get("hint", "")) for k, v in (read_json(DIARY, {}).get("_exe", {}) or {}).items()}
    table = {**KNOWN_GAMES, **learned, **extra}
    ignore = {x.lower() for x in (cfg.get("game.ignore", []) or [])} | NOT_GAMES
    from .. import winutil
    fg = winutil.foreground()
    if fg and fg["exe"]:
        if fg["exe"] in table:
            return table[fg["exe"]]
        if fg["exe"] not in ignore and cfg.get("game.auto_detect", True):
            path = (fg.get("path") or "").lower()
            if fg["fullscreen"] or any(h in path for h in GAME_PATH_HINTS):
                name = _clean_name(fg["exe"], fg["title"])
                return (name, GENERIC_HINT + f" (executável: {fg['exe']})")
    try:
        import psutil
    except ImportError:
        return None
    for p in psutil.process_iter(["name"]):
        n = (p.info.get("name") or "").lower()
        if n in table:
            return table[n]
    return None


def _diary() -> dict:
    return read_json(DIARY, {})


def _diary_save(d: dict) -> None:
    write_json(DIARY, d)


class GameCompanion:
    def __init__(self, app) -> None:
        self.app = app
        self.current: str | None = None
        self.last_comment = 0.0
        self.last_text = ""
        self._sig: list[int] = []
        self._session_start = 0.0
        self._since_note = 0

    def status(self) -> dict:
        d = _diary().get(self.current or "", {})
        return {"enabled": bool(cfg.get("engines.game")), "game": self.current, "last": self.last_text,
                "sessions": d.get("sessions", 0), "minutes": round(d.get("minutes", 0))}

    def diary(self) -> dict:
        return {k: v for k, v in _diary().items() if not k.startswith("_")}

    def _on_change(self, name: str | None) -> None:
        d = _diary()
        if self.current and self._session_start:
            e = d.setdefault(self.current, {})
            e["minutes"] = e.get("minutes", 0) + (time.time() - self._session_start) / 60
            _diary_save(d)
        self.current = name
        self._session_start = time.time() if name else 0
        self._sig = []
        if name:
            d = _diary()
            e = d.setdefault(name, {"first_seen": time.strftime("%Y-%m-%d"), "sessions": 0, "notes": []})
            e["sessions"] = e.get("sessions", 0) + 1
            e["last_played"] = time.strftime("%Y-%m-%d %H:%M")
            _diary_save(d)

    async def loop(self) -> None:
        while True:
            await asyncio.sleep(4)
            if not cfg.get("engines.game"):
                if self.current:
                    self._on_change(None)
                continue
            g = await asyncio.to_thread(detect_game)
            name = g[0] if g else None
            if name != self.current:
                self._on_change(name)
                self.app.bus.emit("game", game=name)
                if name:
                    self.last_comment = 0
            if not g:
                continue
            interval = cfg.get("game.interval_s", 45)
            if time.time() - self.last_comment < interval:
                continue
            if self.app.busy():
                continue
            self.last_comment = time.time()
            try:
                await self.comment(g)
            except Exception as e:  # noqa: BLE001
                self.app.bus.emit("log", level="warn", text=f"game: {e}")

    async def comment(self, g: tuple[str, str], force: bool = False) -> None:
        from ..providers import vision
        img = await asyncio.to_thread(vision.capture_screen)
        sig = await asyncio.to_thread(vision.frame_signature, img)
        diff = vision.frame_diff(self._sig, sig)
        self._sig = sig
        # tela quase parada (menu, loading, pausa): economiza a API, mas fala de vez em quando
        if not force and self._sig and diff < cfg.get("game.min_change", 0.02) and time.time() - self.last_text_ts() < 240:
            return
        d = _diary().get(g[0], {})
        notes = "\n".join("- " + n for n in (d.get("notes") or [])[-8:])
        mem = (f"\nDiário da aventura com este jogo (o que vocês já viveram):\n{notes}\n" if notes else "")
        first = d.get("sessions", 0) <= 1 and not notes
        system = (persona.build_prompt() + "\n" + self.app.emotion.prompt_snippet() +
                  f"\n\nVocê é a parceira de aventura do dono em {g[0]}: joga junto, em qualquer jogo. {g[1]}{mem}\n"
                  + ("Esta é a primeira vez que vocês jogam isto: reconheça o jogo pela tela e mostre empolgação. " if first else "")
                  + "Faça UM comentário curto (máx. 22 palavras) sobre o que está acontecendo AGORA na tela, na sua voz, "
                    "como quem está do lado jogando junto. Leia textos/HUD se ajudar (vida, objetivo, missão). "
                    "Se nada de interessante acontece ou a tela não é do jogo, responda exatamente: SILENCIO.\n"
                    "Opcional: se viu algo marcante para lembrar depois, termine com uma linha 'NOTA: <fato curto>'.")
        text = await asyncio.to_thread(vision.describe, self.app.llm, img, "Comente a cena.", system, 140)
        text = text.strip()
        if not text or "SILENCIO" in text.upper():
            return
        note = ""
        m = re.search(r"\n?NOTA:\s*(.+)$", text, flags=re.S | re.I)
        if m:
            note = m.group(1).strip().splitlines()[0][:140]
            text = text[:m.start()].strip()
        if not text:
            return
        self.last_text = text
        self._ts = time.time()
        if note:
            dd = _diary()
            e = dd.setdefault(g[0], {"first_seen": time.strftime("%Y-%m-%d"), "sessions": 1, "notes": []})
            e.setdefault("notes", []).append(f"{time.strftime('%d/%m')} {note}")
            e["notes"] = e["notes"][-40:]
            if first and g[1].startswith("Jogo que você ainda"):
                pass
            _diary_save(dd)
        self.app.memory.add("main", "assistant", persona.load()["name"], f"[jogo {g[0]}] {text}")
        self.app.bus.emit("message", role="assistant", text=text, source="game", conv="main")
        if cfg.get("game.speak", True):
            await self.app.speak(text)

    def last_text_ts(self) -> float:
        return getattr(self, "_ts", 0.0)

    async def ask(self, question: str, zoom: tuple | None = None, window: bool = False) -> str:
        """Olhar a tela sob demanda e responder (usado pela ferramenta game_look e por voz)."""
        from ..providers import vision
        g = self.current or "o que está na tela"
        img = await asyncio.to_thread(
            lambda: vision.capture_zoom(zoom) if zoom else vision.capture_screen(window=window))
        sys_ = (persona.build_prompt() + f"\nVocê está olhando a tela do dono ({g}). Responda de forma útil e curta, na sua voz. "
                "Nunca revele posição de inimigos em jogos competitivos.")
        return await asyncio.to_thread(vision.describe, self.app.llm, img, question or "O que está acontecendo?", sys_, 400)
