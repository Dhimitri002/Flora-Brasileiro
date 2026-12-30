"""Controle do PC (Windows): abrir/fechar apps, teclas, volume, mídia, janelas, arquivos, comandos."""
from __future__ import annotations

import difflib
import json
import os
import platform
import subprocess
import time
import webbrowser
from pathlib import Path

from ..config import DATA, cfg

APPS_FILE = DATA / "apps.json"
IS_WIN = platform.system() == "Windows"

DEFAULT_APPS = {
    "bloco de notas": {"target": "notepad", "aliases": ["notepad", "notas"], "process": "notepad.exe"},
    "calculadora": {"target": "calc", "aliases": ["calc"], "process": "calculatorapp.exe"},
    "navegador": {"target": "https://www.google.com", "aliases": ["chrome", "edge", "internet", "browser"], "process": ""},
    "youtube": {"target": "https://www.youtube.com", "aliases": ["yt"], "process": ""},
    "minecraft": {"target": "minecraft:", "aliases": ["mine"], "process": "minecraft.windows.exe"},
    "explorador": {"target": "explorer", "aliases": ["arquivos", "pastas"], "process": ""},
    "configurações": {"target": "ms-settings:", "aliases": ["settings"], "process": ""},
}
_discovered: dict[str, str] | None = None


def _load_apps() -> dict:
    try:
        saved = json.loads(APPS_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        saved = {}
    if not APPS_FILE.exists():
        APPS_FILE.write_text(json.dumps(DEFAULT_APPS, indent=2, ensure_ascii=False), encoding="utf-8")
    return {**DEFAULT_APPS, **saved}


def _discover() -> dict[str, str]:
    """Varre os atalhos do Menu Iniciar para achar qualquer programa instalado."""
    global _discovered
    if _discovered is not None:
        return _discovered
    found: dict[str, str] = {}
    if IS_WIN:
        roots = [Path(os.environ.get("ProgramData", "")) / "Microsoft/Windows/Start Menu/Programs",
                 Path(os.environ.get("APPDATA", "")) / "Microsoft/Windows/Start Menu/Programs"]
        for r in roots:
            if r.exists():
                for p in r.rglob("*.lnk"):
                    found[p.stem.lower()] = str(p)
    _discovered = found
    return found


def _match(name: str) -> tuple[str, str] | None:
    name = name.lower().strip()
    apps = _load_apps()
    for k, v in apps.items():
        if name == k.lower() or name in [a.lower() for a in v.get("aliases", [])]:
            return k, v["target"]
    disc = _discover()
    if name in disc:
        return name, disc[name]
    pool = list(disc) + list(apps)
    close = difflib.get_close_matches(name, pool, n=1, cutoff=0.6)
    if close:
        c = close[0]
        return c, apps[c]["target"] if c in apps else disc[c]
    for k in pool:
        if name in k:
            return k, apps[k]["target"] if k in apps else disc[k]
    return None


def open_app(name: str) -> str:
    m = _match(name)
    if not m:
        return f"Não encontrei o app '{name}'. Edite data/apps.json ou diga o nome exato do atalho."
    label, target = m
    if target.startswith(("http://", "https://")):
        webbrowser.open(target)
    elif IS_WIN:
        try:
            os.startfile(target)  # type: ignore[attr-defined]
        except OSError:
            subprocess.Popen(f'start "" "{target}"', shell=True)
    else:
        subprocess.Popen(["xdg-open", target])
    return f"Abri '{label}'."


def close_app(name: str) -> str:
    import psutil
    m = _match(name)
    label = m[0] if m else name
    apps = _load_apps()
    procs = [apps.get(label, {}).get("process", "").lower()] if label in apps else []
    procs = [p for p in procs if p] or [label.lower().replace(" ", "") + ".exe", label.lower() + ".exe"]
    n = 0
    for p in psutil.process_iter(["name"]):
        if (p.info.get("name") or "").lower() in procs:
            try:
                p.terminate()
                n += 1
            except psutil.Error:
                pass
    return f"Fechei {n} processo(s) de '{label}'." if n else f"'{label}' não estava aberto."


def open_url(url: str, query: str = "") -> str:
    if query:
        import urllib.parse
        if "youtube" in url:
            url = "https://www.youtube.com/results?search_query=" + urllib.parse.quote(query)
        else:
            url = "https://www.google.com/search?q=" + urllib.parse.quote_plus(query)
    webbrowser.open(url)
    return f"Abri {url}"


def press_keys(keys: str) -> str:
    """Ex.: 'ctrl+c', 'win+d', 'alt+tab', 'enter'."""
    import pyautogui
    pyautogui.hotkey(*[k.strip() for k in keys.lower().split("+")])
    return f"Apertei {keys}."


def type_text(text: str) -> str:
    import pyautogui
    pyautogui.write(text, interval=0.01)
    return "Digitei o texto."


def media_control(action: str) -> str:
    """play_pause | next | prev | mute | volume_up | volume_down"""
    import pyautogui
    keymap = {"play_pause": "playpause", "next": "nexttrack", "prev": "prevtrack", "mute": "volumemute",
              "volume_up": "volumeup", "volume_down": "volumedown"}
    k = keymap.get(action)
    if not k:
        return f"Ação desconhecida. Use: {', '.join(keymap)}"
    pyautogui.press(k)
    return f"Mídia: {action}"


def list_windows() -> str:
    try:
        import win32gui
    except ImportError:
        return "pywin32 não instalado."
    out = []

    def cb(h, _):
        t = win32gui.GetWindowText(h)
        if t and win32gui.IsWindowVisible(h):
            out.append(t)
    win32gui.EnumWindows(cb, None)
    return "\n".join(out[:40])


def list_processes(limit: int = 15) -> str:
    import psutil
    procs = sorted(psutil.process_iter(["name", "memory_percent"]), key=lambda p: p.info.get("memory_percent") or 0, reverse=True)
    return "\n".join(f"{p.info['name']} ({p.info['memory_percent']:.1f}% RAM)" for p in procs[:int(limit)])


def system_status() -> str:
    import psutil
    vm = psutil.virtual_memory()
    bat = getattr(psutil, "sensors_battery", lambda: None)()
    s = f"CPU {psutil.cpu_percent(interval=0.5)}% | RAM {vm.percent}% de {vm.total // 2**30} GB"
    for part in ("C:\\", "D:\\", "/"):
        try:
            d = psutil.disk_usage(part)
            s += f" | Disco {part} {d.percent}%"
        except OSError:
            pass
    if bat:
        s += f" | Bateria {bat.percent:.0f}%"
    return s


def _allowed(path: str) -> Path:
    p = Path(path).expanduser().resolve()
    roots = [Path(r).expanduser().resolve() for r in cfg.get("tools.allowed_folders", [])]
    roots.append(DATA.resolve())
    if not any(str(p).startswith(str(r)) for r in roots):
        raise PermissionError(f"Pasta fora das permitidas. Libere em Configurações > Ferramentas > pastas permitidas: {p.parent}")
    return p


def read_file(path: str) -> str:
    p = _allowed(path)
    return p.read_text(encoding="utf-8", errors="replace")[:5000]


def list_dir(path: str) -> str:
    p = _allowed(path)
    return "\n".join(sorted(x.name + ("/" if x.is_dir() else "") for x in p.iterdir())[:80])


def write_file(path: str, content: str) -> str:
    p = _allowed(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf-8")
    return f"Gravei {p}"


def run_command(command: str) -> str:
    r = subprocess.run(command, shell=True, capture_output=True, text=True, timeout=60)
    return ((r.stdout or "") + (r.stderr or ""))[:3000] or f"(sem saída, código {r.returncode})"


def register(reg) -> None:
    g = "pc"
    reg.register("open_app", "abre um programa/jogo/site pelo nome", {"name": "nome do app"}, group=g, owner_only=True)(open_app)
    reg.register("close_app", "fecha um programa", {"name": "nome do app"}, group=g, owner_only=True, risk="ask")(close_app)
    reg.register("open_url", "abre um link ou pesquisa no navegador", {"url": "endereço", "query": "(opcional) termo de busca"}, group=g, owner_only=True)(open_url)
    reg.register("press_keys", "aperta um atalho de teclado, ex. ctrl+c", {"keys": "combinação"}, group=g, owner_only=True, risk="ask")(press_keys)
    reg.register("type_text", "digita texto onde o cursor estiver", {"text": "texto"}, group=g, owner_only=True, risk="ask")(type_text)
    reg.register("media_control", "controla música/volume", {"action": "play_pause|next|prev|mute|volume_up|volume_down"}, group=g, owner_only=True)(media_control)
    reg.register("list_windows", "lista as janelas abertas", {}, group=g, owner_only=True)(list_windows)
    reg.register("list_processes", "lista os processos que mais usam RAM", {"limit": "quantidade"}, group=g, owner_only=True)(list_processes)
    reg.register("system_status", "CPU, RAM, disco e bateria", {}, group=g)(system_status)
    reg.register("read_file", "lê um arquivo de texto de uma pasta permitida", {"path": "caminho"}, group=g, owner_only=True)(read_file)
    reg.register("list_dir", "lista uma pasta permitida", {"path": "caminho"}, group=g, owner_only=True)(list_dir)
    reg.register("write_file", "grava um arquivo numa pasta permitida", {"path": "caminho", "content": "texto"}, group=g, owner_only=True, risk="ask")(write_file)
    reg.register("run_command", "executa um comando no terminal do Windows", {"command": "comando"}, group=g, owner_only=True, risk="ask")(run_command)
    _ = time
