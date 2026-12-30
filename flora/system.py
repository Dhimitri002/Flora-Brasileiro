"""Utilidades de sistema: IPs da rede, QR code, firewall, iniciar com o Windows, logs, Node.js."""
from __future__ import annotations

import ipaddress
import os
import shutil
import socket
import subprocess
import sys
import threading

from .config import DATA, ROOT, cfg

NO_WINDOW = 0x08000000 if os.name == "nt" else 0
_tasks: dict[str, dict] = {}


def lan_ips() -> list[dict]:
    """Endereços da rede local (Wi-Fi/Ethernet), o mais provável primeiro."""
    found: list[tuple[str, str]] = []
    try:
        import psutil
        for iface, addrs in psutil.net_if_addrs().items():
            for a in addrs:
                if a.family == socket.AF_INET:
                    found.append((iface, a.address))
    except Exception:  # noqa: BLE001
        try:
            for ip in socket.gethostbyname_ex(socket.gethostname())[2]:
                found.append(("rede", ip))
        except OSError:
            pass
    out = []
    for iface, ip in found:
        try:
            addr = ipaddress.ip_address(ip)
        except ValueError:
            continue
        if addr.is_loopback or addr.is_link_local:
            continue
        low = iface.lower()
        virtual = any(w in low for w in ("vethernet", "virtualbox", "vmware", "wsl", "docker", "hyper-v", "loopback", "tailscale", "zerotier"))
        out.append({"iface": iface, "ip": ip, "private": addr.is_private, "virtual": virtual})
    out.sort(key=lambda x: (x["virtual"], not x["ip"].startswith("192.168."), not x["private"]))
    try:        # rota padrão (a placa realmente usada)
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))
        main = s.getsockname()[0]
        s.close()
        out.sort(key=lambda x: x["ip"] != main)
    except OSError:
        pass
    return out


def qr_svg(text: str, border: int = 4) -> str | None:
    """QR em SVG que escala sozinho (sem width/height fixos), com margem branca de 4 módulos para a câmera ler."""
    try:
        import io
        import re
        import segno
        buf = io.BytesIO()
        segno.make(text, error="m").save(buf, kind="svg", scale=1, border=border, dark="#000000", light="#ffffff",
                                         xmldecl=False, svgns=True, nl=False)
        svg = buf.getvalue().decode("utf-8")
        m = re.search(r'<svg[^>]*?\swidth="(\d+)"', svg)
        size = int(m.group(1)) if m else 0
        if size:
            svg = re.sub(r'\s(width|height)="[^"]*"', "", svg, count=2)
            vb = f' viewBox="0 0 {size} {size}"'
        else:                                            # já tem viewBox: só tira o tamanho fixo
            svg = re.sub(r'\s(width|height)="[^"]*"', "", svg, count=2)
            vb = "" if "viewBox" in svg else ' viewBox="0 0 41 41"'
        return svg.replace("<svg", '<svg' + vb + ' preserveAspectRatio="xMidYMid meet" shape-rendering="crispEdges"', 1)
    except Exception:  # noqa: BLE001
        return None


def _ps(cmd: str, timeout: int = 30) -> subprocess.CompletedProcess:
    return subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", cmd],
                          capture_output=True, text=True, timeout=timeout, creationflags=NO_WINDOW)


# ---------------------------------------------------------------- firewall
def firewall_status() -> dict:
    if os.name != "nt":
        return {"supported": False}
    try:
        r = subprocess.run(["netsh", "advfirewall", "firewall", "show", "rule", "name=Flora Web"],
                           capture_output=True, text=True, timeout=15, creationflags=NO_WINDOW)
        return {"supported": True, "open": "Flora Web" in r.stdout and "No rules" not in r.stdout}
    except Exception as e:  # noqa: BLE001
        return {"supported": True, "open": False, "error": str(e)[:100]}


def firewall_open(port: int, profiles: str = "private,domain") -> str:
    """Cria a regra de entrada para a porta da Flora (o Windows pede permissão de administrador)."""
    if os.name != "nt":
        return "Só necessário no Windows."
    args = (f"advfirewall firewall add rule name='Flora Web' dir=in action=allow protocol=TCP "
            f"localport={int(port)} profile={profiles}")
    r = _ps(f"Start-Process netsh -ArgumentList \"{args}\" -Verb RunAs -Wait -WindowStyle Hidden", 90)
    st = firewall_status()
    if st.get("open"):
        return "Porta liberada no firewall."
    return "Não consegui liberar (você recusou a janela do administrador?). " + (r.stderr or "")[:120]


# --------------------------------------------------------- iniciar com o Windows
def _startup_lnk() -> str:
    return os.path.join(os.environ.get("APPDATA", ""), "Microsoft", "Windows", "Start Menu", "Programs", "Startup", "Flora.lnk")


def autostart_get() -> bool:
    return os.name == "nt" and os.path.exists(_startup_lnk())


def autostart_set(on: bool) -> bool:
    if os.name != "nt":
        return False
    lnk = _startup_lnk()
    if not on:
        try:
            os.remove(lnk)
        except OSError:
            pass
        cfg.set("ui.autostart", False)
        return True
    py = sys.executable
    pyw = py[:-4] + "w.exe" if py.lower().endswith("python.exe") else py
    cmd = ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut('%s');$s.TargetPath='%s';$s.Arguments='-m flora';"
           "$s.WorkingDirectory='%s';$s.WindowStyle=7;$s.Save()" % (lnk, pyw, str(ROOT)))
    _ps(cmd)
    cfg.set("ui.autostart", os.path.exists(lnk))
    return os.path.exists(lnk)


# ------------------------------------------------------------------- logs
def tail_log(lines: int = 200) -> str:
    p = DATA / "flora.log"
    if not p.exists():
        return ""
    try:
        with open(p, "rb") as f:
            f.seek(0, os.SEEK_END)
            size = f.tell()
            f.seek(max(0, size - 60000))
            data = f.read().decode("utf-8", "replace")
        return "\n".join(data.splitlines()[-lines:])
    except OSError:
        return ""


# ---------------------------------------------------------------- Node.js
def task_status(name: str) -> dict:
    return _tasks.get(name, {"running": False, "msg": ""})


def install_node() -> dict:
    """winget install OpenJS.NodeJS.LTS em segundo plano (necessário para MCP via npx)."""
    if shutil.which("node"):
        return {"running": False, "msg": "Node.js já está instalado."}
    if os.name != "nt" or not shutil.which("winget"):
        return {"running": False, "msg": "Instale o Node.js em nodejs.org (versão LTS) e reinicie a Flora."}
    if _tasks.get("node", {}).get("running"):
        return _tasks["node"]
    _tasks["node"] = {"running": True, "msg": "Instalando Node.js (alguns minutos)…"}

    def work() -> None:
        r = subprocess.run(["winget", "install", "-e", "--id", "OpenJS.NodeJS.LTS", "--silent",
                            "--accept-package-agreements", "--accept-source-agreements"],
                           capture_output=True, text=True, creationflags=NO_WINDOW)
        ok = r.returncode == 0 or "já está instalado" in r.stdout.lower() or "already" in r.stdout.lower()
        _tasks["node"] = {"running": False, "ok": ok,
                          "msg": "Node.js instalado. Reinicie a Flora para ele ser encontrado." if ok else
                          "winget falhou: " + (r.stdout or r.stderr)[-150:]}
    threading.Thread(target=work, daemon=True).start()
    return _tasks["node"]


def ensure_chromium() -> dict:
    """Baixa o Chromium do Playwright (gerador de imagens Perchance e navegador oculto)."""
    if _tasks.get("chromium", {}).get("running"):
        return _tasks["chromium"]
    _tasks["chromium"] = {"running": True, "msg": "Baixando o navegador (uns 150 MB)…"}

    def work() -> None:
        py = sys.executable
        if py.lower().endswith("pythonw.exe"):
            py = py[:-5] + ".exe"
        r = subprocess.run([py, "-m", "playwright", "install", "chromium"], capture_output=True, text=True,
                           creationflags=NO_WINDOW)
        _tasks["chromium"] = {"running": False, "ok": r.returncode == 0,
                              "msg": "Navegador instalado." if r.returncode == 0 else "Falhou: " + (r.stderr or r.stdout)[-160:]}
    threading.Thread(target=work, daemon=True).start()
    return _tasks["chromium"]
