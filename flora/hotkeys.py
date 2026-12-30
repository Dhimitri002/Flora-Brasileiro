"""Atalhos globais (pynput): funcionam com a Flora em segundo plano.

ui.hotkey_show  -> abre a janela     (padrão ctrl+alt+f)
ui.hotkey_ptt   -> liga/desliga a escuta por voz (padrão ctrl+alt+space)
"""
from __future__ import annotations

from .config import cfg


def _fmt(combo: str) -> str:
    return "+".join(f"<{p}>" if len(p) > 1 else p for p in combo.lower().replace(" ", "").split("+"))


def start(flora, show_cb) -> object | None:
    if not cfg.get("ui.hotkeys", True):
        return None
    try:
        from pynput import keyboard
    except Exception as e:  # noqa: BLE001
        flora.bus.emit("log", level="debug", text=f"atalhos indisponíveis: {e}")
        return None

    def toggle_voice() -> None:
        if flora.voice and flora.voice.running:
            flora.stop_voice()
            flora.bus.emit("toast", level="info", text="Escuta desligada")
        else:
            flora.start_voice()
            flora.bus.emit("toast", level="info", text="Escutando")

    try:
        hk = keyboard.GlobalHotKeys({_fmt(cfg.get("ui.hotkey_show", "ctrl+alt+f")): show_cb,
                                     _fmt(cfg.get("ui.hotkey_ptt", "ctrl+alt+space")): toggle_voice,
                                     _fmt("ctrl+alt+s"): flora.stop_speaking})
        hk.daemon = True
        hk.start()
        return hk
    except Exception as e:  # noqa: BLE001
        flora.bus.emit("log", level="warn", text=f"atalhos: {e}")
        return None
