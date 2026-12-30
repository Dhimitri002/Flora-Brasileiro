"""Ponte HomeKit: a Flora aparece no app Casa do iPhone como uma ponte com interruptores.

Limites honestos: isso deixa o iPhone/Siri CONTROLAR a Flora (ouvindo, modo jogo, calada, bom dia).
Para a Flora controlar aparelhos HomeKit de verdade, use o Home Assistant (página Casa inteligente).
"""
from __future__ import annotations

import asyncio
import io
import threading
from pathlib import Path

from .config import DATA, cfg

# chave -> (rótulo, tipo). state = liga/desliga de verdade; pulse = botão (liga, executa e volta a desligar); dimmer = lâmpada cujo brilho é um nível
CATALOG = {
    "ouvindo": ("Flora ouvindo", "state"),
    "jogo": ("Modo jogo", "state"),
    "calada": ("Flora calada", "state"),
    "vtuber": ("Corpo VTuber", "state"),
    "palco": ("Live (responder chat)", "state"),
    "bom_dia": ("Bom dia da Flora", "pulse"),
    "boa_noite": ("Boa noite da Flora", "pulse"),
    "cinema": ("Modo cinema", "pulse"),
    "foco": ("Modo foco", "pulse"),
    "travar_pc": ("Travar o PC", "pulse"),
    "tocar_pausar": ("Música tocar/pausar", "pulse"),
    "proxima": ("Próxima música", "pulse"),
    "anterior": ("Música anterior", "pulse"),
    "mutar": ("Mutar/desmutar PC", "pulse"),
    "olhar_tela": ("Flora olha a tela", "pulse"),
    "calar_agora": ("Calar a Flora agora", "pulse"),
    "dancar": ("Flora dança", "pulse"),
    "acenar": ("Flora acena", "pulse"),
    "print": ("Tirar print da tela", "pulse"),
    "volume": ("Volume do PC", "dimmer"),
    "voz_vol": ("Volume da voz da Flora", "dimmer"),
}
LABELS = {k: v[0] for k, v in CATALOG.items()}
DEFAULT_SWITCHES = ["ouvindo", "jogo", "calada", "bom_dia", "boa_noite", "cinema", "vtuber", "palco", "travar_pc",
                    "tocar_pausar", "proxima", "mutar", "olhar_tela", "calar_agora", "dancar", "volume"]


def available() -> bool:
    try:
        import pyhap  # noqa: F401
        return True
    except ImportError:
        return False


def _keys() -> list[str]:
    ks = cfg.get("homekit.switches") or DEFAULT_SWITCHES
    if set(ks) == {"ouvindo", "jogo", "calada", "bom_dia"}:      # lista antiga (v1.5): usa o conjunto novo
        ks = DEFAULT_SWITCHES
    return [k for k in ks if k in CATALOG]


class HomeKitBridge:
    def __init__(self, app) -> None:
        self.app = app
        self.driver = None
        self.thread: threading.Thread | None = None
        self.loop: asyncio.AbstractEventLoop | None = None
        self.error = ""
        self.pincode = ""
        self.uri = ""

    # ---------------------------------------------------------------- ações
    def _tool(self, name: str, args: dict | None = None) -> None:
        from .tools.registry import Ctx
        if getattr(self.app, "loop", None):
            asyncio.run_coroutine_threadsafe(self.app.tools.call(name, args or {}, Ctx(source="ui")), self.app.loop)

    def _act(self, key: str, on) -> None:
        app = self.app

        def run() -> None:
            try:
                if key == "ouvindo":
                    (app.start_voice if on else app.stop_voice)()
                elif key == "jogo":
                    cfg.set("engines.game", bool(on))
                elif key == "calada":
                    cfg.set("tts.enabled", not on)
                    if on:
                        app.stop_speaking()
                elif key == "vtuber":
                    cfg.set("vtuber.enabled", bool(on))
                    if on and getattr(app, "loop", None):
                        app.loop.call_soon_threadsafe(app.vtuber.start, app.loop)
                    elif not on:
                        app.vtuber.stop()
                elif key == "palco":
                    cfg.set("stage.reply_mode", "mencoes" if on else "desligado")
                elif key == "volume":
                    self._tool("set_volume", {"percent": int(on)})
                elif key == "voz_vol":
                    cfg.set("tts.volume", int(on))
                elif key == "bom_dia" and on and getattr(app, "loop", None):
                    from .tools.registry import Ctx
                    asyncio.run_coroutine_threadsafe(
                        app.brain.chat("bom dia! me dá um resumo rápido do meu dia", Ctx(source="ui")), app.loop)
                elif key in ("boa_noite", "cinema", "foco") and on:
                    self._tool("routine_run", {"name": {"boa_noite": "boa noite", "cinema": "cinema", "foco": "foco"}[key]})
                elif key == "travar_pc" and on:
                    import sys
                    if sys.platform == "win32":
                        import ctypes
                        ctypes.windll.user32.LockWorkStation()
                elif key in ("tocar_pausar", "proxima", "anterior", "mutar") and on:
                    self._tool("media_control", {"action": {"tocar_pausar": "play_pause", "proxima": "next", "anterior": "prev", "mutar": "mute"}[key]})
                elif key == "olhar_tela" and on and getattr(app, "loop", None):
                    from .tools.registry import Ctx
                    asyncio.run_coroutine_threadsafe(
                        app.brain.chat("olha minha tela e me diz em uma frase o que está acontecendo", Ctx(source="ui")), app.loop)
                elif key == "calar_agora" and on:
                    app.stop_speaking()
                elif key in ("dancar", "acenar") and on:
                    self._tool("vtuber_animate", {"name": "dancar" if key == "dancar" else "acenar"})
                elif key == "print" and on:
                    self._tool("screenshot_save")
            except Exception as e:  # noqa: BLE001
                self.error = f"ação {key}: {e}"
        threading.Thread(target=run, daemon=True).start()

    def _state(self, key: str):
        try:
            if key == "ouvindo":
                return bool(self.app.voice and self.app.voice.running)
            if key == "jogo":
                return bool(cfg.get("engines.game"))
            if key == "calada":
                return not cfg.get("tts.enabled", True)
            if key == "vtuber":
                return bool(cfg.get("vtuber.enabled"))
            if key == "palco":
                return cfg.get("stage.reply_mode", "mencoes") != "desligado"
            if key == "voz_vol":
                return int(cfg.get("tts.volume", 100))
            if key == "volume":
                return int(getattr(self, "_vol", 50))
        except Exception:  # noqa: BLE001
            pass
        return False

    # ----------------------------------------------------------------- vida
    def start(self) -> str:
        if self.running:
            return "já está ligada"
        if not available():
            self.error = "HAP-python não instalado (pip install HAP-python)"
            return self.error
        from pyhap.accessory import Accessory, Bridge
        from pyhap.accessory_driver import AccessoryDriver
        from pyhap.const import CATEGORY_LIGHTBULB, CATEGORY_SWITCH

        bridge_self = self
        keys = _keys()

        class FloraSwitch(Accessory):
            category = CATEGORY_SWITCH

            def __init__(self, driver, display_name, key):
                super().__init__(driver, display_name)
                self.key = key
                self.pulse = CATALOG[key][1] == "pulse"
                s = self.add_preload_service("Switch")
                self.on = s.configure_char("On", setter_callback=self._set)
                self.on.set_value(False if self.pulse else bool(bridge_self._state(key)))

            def _set(self, value):
                bridge_self._act(self.key, bool(value))
                if self.pulse and value:
                    self.driver.add_job(self._reset)

            async def _reset(self):
                await asyncio.sleep(1.5)
                self.on.set_value(False)

            @Accessory.run_at_interval(5)
            async def run(self):
                if not self.pulse:
                    self.on.set_value(bool(bridge_self._state(self.key)))

        class FloraDimmer(Accessory):
            """Lâmpada cujo brilho é um volume (0-100%)."""
            category = CATEGORY_LIGHTBULB

            def __init__(self, driver, display_name, key):
                super().__init__(driver, display_name)
                self.key = key
                s = self.add_preload_service("Lightbulb", chars=["Brightness"])
                self.on = s.configure_char("On", setter_callback=self._on)
                self.br = s.configure_char("Brightness", setter_callback=self._br)
                v = int(bridge_self._state(key) or 50)
                self.br.set_value(v)
                self.on.set_value(v > 0)

            def _br(self, value):
                bridge_self._act(self.key, int(value))
                if self.key == "volume":
                    bridge_self._vol = int(value)

            def _on(self, value):
                if not value:
                    bridge_self._act(self.key, 0)
                else:
                    bridge_self._act(self.key, int(self.br.value or 50))

        self.error = ""
        ready = threading.Event()

        def target() -> None:
            try:
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
                self.loop = loop
                persist = Path(DATA) / "homekit.state"
                addr = cfg.get("homekit.address") or None
                if not addr:
                    try:
                        from .server import lan_ip
                        addr = lan_ip()
                        if addr.startswith("127."):
                            addr = None
                    except Exception:  # noqa: BLE001
                        addr = None
                drv = AccessoryDriver(port=int(cfg.get("homekit.port", 51826)), persist_file=str(persist), loop=loop, address=addr)
                br = Bridge(drv, cfg.get("homekit.name", "Flora"))
                for k in keys:
                    br.add_accessory((FloraDimmer if CATALOG[k][1] == "dimmer" else FloraSwitch)(drv, LABELS[k], k))
                drv.add_accessory(accessory=br)
                self.driver = drv
                self.pincode = drv.state.pincode.decode()
                self.uri = br.xhm_uri()
                drv.start_service()
                ready.set()
                loop.run_forever()
            except Exception as e:  # noqa: BLE001
                self.error = f"{type(e).__name__}: {e}"
                if "address already in use" in str(e).lower() or "10048" in str(e):
                    self.error += " — a porta já está em uso (talvez outra Flora aberta). Feche-a ou mude homekit.port."
                ready.set()

        self.thread = threading.Thread(target=target, daemon=True, name="flora-homekit")
        self.thread.start()
        ready.wait(15)
        return self.error or "ligada"

    @property
    def running(self) -> bool:
        return bool(self.thread and self.thread.is_alive() and self.driver and not self.error)

    def stop(self) -> None:
        d, lp = self.driver, self.loop
        if d and lp:
            try:
                asyncio.run_coroutine_threadsafe(d.async_stop(), lp).result(5)
            except Exception:  # noqa: BLE001
                pass
            lp.call_soon_threadsafe(lp.stop)
        self.driver = None
        self.thread = None

    def info(self) -> dict:
        paired = bool(self.driver and self.driver.state.paired)
        qr = ""
        if self.uri:
            try:
                from .system import qr_svg
                qr = qr_svg(self.uri) or ""
            except Exception:  # noqa: BLE001
                pass
        return {"available": available(), "running": self.running, "error": self.error, "pincode": self.pincode,
                "paired": paired, "qr_svg": qr, "name": cfg.get("homekit.name", "Flora"),
                "switches": [{"key": k, "label": LABELS[k], "kind": CATALOG[k][1]} for k in _keys()],
                "catalog": [{"key": k, "label": v[0], "kind": v[1]} for k, v in CATALOG.items()]}


def open_firewall() -> str:
    """Pede (com a janela de permissão do Windows/UAC) para liberar a porta da ponte e o mDNS (Bonjour) no firewall."""
    import os
    import subprocess
    if os.name != "nt":
        return "Só necessário no Windows."
    port = int(cfg.get("homekit.port", 51826))
    cmds = (f"netsh advfirewall firewall add rule name='Flora HomeKit TCP' dir=in action=allow protocol=TCP localport={port} profile=any; "
            "netsh advfirewall firewall add rule name='Flora HomeKit mDNS' dir=in action=allow protocol=UDP localport=5353 profile=any")
    try:
        subprocess.Popen(["powershell", "-NoProfile", "-Command", f"Start-Process powershell -Verb RunAs -WindowStyle Hidden -ArgumentList \"-NoProfile -Command {cmds}\""],
                         creationflags=0x08000000)
        return "Aceite a janela de permissão do Windows (UAC) para liberar o firewall."
    except Exception as e:  # noqa: BLE001
        return f"Não consegui abrir o pedido de permissão: {e}"
