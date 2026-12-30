"""Ponto de entrada: janela desktop (pywebview) + ícone na bandeja (pystray) + serviços em segundo plano.

  python -m flora            -> janela + bandeja
  python -m flora --headless -> só serviços (acesse http://127.0.0.1:8787 ou pelo celular)
"""
from __future__ import annotations

import argparse
import sys
import threading
import webbrowser

from .app import FloraApp
from .config import cfg


ASSETS = __import__("pathlib").Path(__file__).resolve().parent / "assets"


def _tray_image():
    from PIL import Image
    try:
        return Image.open(ASSETS / "icon.png").convert("RGBA").resize((64, 64))
    except Exception:  # noqa: BLE001
        from PIL import ImageDraw
        im = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
        ImageDraw.Draw(im).ellipse((4, 4, 60, 60), fill=(207, 211, 255, 255))
        return im


def _set_app_identity() -> None:
    """Windows: ícone próprio na barra de tarefas (em vez do ícone do Python)."""
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("LoborgyStudios.Flora")
        except Exception:  # noqa: BLE001
            pass


def _apply_window_icon() -> None:
    if sys.platform != "win32":
        return
    try:
        import ctypes
        import time
        u = ctypes.windll.user32
        ico = str(ASSETS / "icon.ico")
        for _ in range(40):
            hwnd = u.FindWindowW(None, "Flora")
            if hwnd:
                big = u.LoadImageW(None, ico, 1, 256, 256, 0x10)
                small = u.LoadImageW(None, ico, 1, 32, 32, 0x10)
                u.SendMessageW(hwnd, 0x80, 1, big)
                u.SendMessageW(hwnd, 0x80, 0, small)
                return
            time.sleep(.5)
    except Exception:  # noqa: BLE001
        pass


def _wait_port(port: int, secs: int = 60) -> bool:
    import socket
    import time
    end = time.time() + secs
    while time.time() < end:
        try:
            socket.create_connection(("127.0.0.1", port), timeout=0.5).close()
            return True
        except OSError:
            time.sleep(0.3)
    return False


def _already_running(port: int) -> bool:
    """Outra Flora já está de pé nesta porta? (evita duas instâncias brigando pela porta e pelo microfone)"""
    import json
    import urllib.request
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/ping", timeout=1.5) as r:
            return json.loads(r.read().decode()).get("app") == "flora"
    except Exception:  # noqa: BLE001
        return False


def main() -> None:
    _set_app_identity()
    from .config import DATA
    if sys.stdout is None or sys.stderr is None or getattr(sys, "frozen", False) or sys.executable.lower().endswith("pythonw.exe"):
        log = open(DATA / "flora.log", "a", encoding="utf-8", buffering=1)  # pythonw não tem console: grava erros aqui
        sys.stdout = sys.stderr = log
    ap = argparse.ArgumentParser()
    ap.add_argument("--headless", action="store_true")
    ap.add_argument("--no-tray", action="store_true", help="sem ícone na bandeja (usado pela casca Tauri)")
    ap.add_argument("--browser", action="store_true", help="abre no navegador em vez da janela")
    ap.add_argument("--reset-login", action="store_true", help="apaga a senha do login (esqueci a senha)")
    args = ap.parse_args()
    if args.reset_login:
        from . import auth
        auth.remove_password()
        print("Senha removida. Abra a Flora e crie outra em Segurança.")
        return

    port = cfg.get("web.port", 8787)
    if _already_running(port) and not args.headless:
        print("Flora já está aberta; mostrando a janela existente.")
        webbrowser.open(f"http://127.0.0.1:{port}/")
        return

    flora = FloraApp()
    flora.run_background()
    flora.ready.wait(timeout=30)
    if not _wait_port(cfg.get("web.port", 8787)):
        print("ERRO: o servidor da Flora não subiu. Veja data/flora.log e rode Flora_debug.bat.")
    url = f"http://127.0.0.1:{cfg.get('web.port', 8787)}/"
    if cfg.get("web.https"):
        url = url.replace("http://", "https://")

    window = None
    quit_evt = threading.Event()

    def show():
        if window:
            window.show()
        else:
            webbrowser.open(url)

    def quit_all(icon=None, item=None):
        quit_evt.set()
        if icon:
            icon.stop()
        if window:
            window.destroy()
        import os
        os._exit(0)

    try:
        if args.no_tray:
            raise RuntimeError("bandeja desativada")
        import pystray
        menu = pystray.Menu(
            pystray.MenuItem("Abrir Flora", lambda i, it: show(), default=True),
            pystray.MenuItem("Escuta por voz", lambda i, it: (flora.stop_voice() if flora.voice and flora.voice.running else flora.start_voice()),
                             checked=lambda it: bool(flora.voice and flora.voice.running)),
            pystray.MenuItem("Companhia de jogo", lambda i, it: cfg.set("engines.game", not cfg.get("engines.game")),
                             checked=lambda it: bool(cfg.get("engines.game"))),
            pystray.MenuItem("Parar de falar", lambda i, it: flora.stop_speaking()),
            pystray.MenuItem("Reiniciar Flora", lambda i, it: __import__("flora.updater", fromlist=["x"]).restart()),
            pystray.MenuItem("Sair", quit_all))
        icon = pystray.Icon("flora", _tray_image(), "Flora", menu)
        icon.run_detached()
    except Exception as e:  # noqa: BLE001
        if not args.no_tray:
            print("bandeja indisponível:", e)
        icon = None

    from . import hotkeys
    hotkeys.start(flora, show)

    if args.headless or args.browser:
        if args.browser:
            webbrowser.open(url)
        try:
            quit_evt.wait()
        except KeyboardInterrupt:
            quit_all(icon)
        return

    try:
        import webview
        window = webview.create_window("Flora", url, width=1100, height=760, background_color="#0b0b0d",
                                       hidden=bool(cfg.get("ui.start_minimized")))

        def on_closing():
            window.hide()        # fecha para a bandeja; "Sair" encerra de verdade
            return False
        window.events.closing += on_closing
        threading.Thread(target=_apply_window_icon, daemon=True).start()
        webview.start(private_mode=False, storage_path=str(DATA / "webview"))
    except Exception as e:  # noqa: BLE001
        print("janela indisponível, abrindo no navegador:", e)
        webbrowser.open(url)
        quit_evt.wait()


if __name__ == "__main__":
    sys.exit(main())
