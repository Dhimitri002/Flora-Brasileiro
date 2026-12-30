"""Lógica do instalador (sem interface, para poder testar): achar/instalar o Python certo e instalar pacotes
de forma tolerante (um pacote que falha não derruba o resto)."""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Callable

IS_WIN = os.name == "nt"
NOWIN = 0x08000000 if IS_WIN else 0
SUPPORTED = [(3, 12), (3, 13), (3, 11), (3, 10)]       # ordem de preferência
Log = Callable[[str], None]

COMPONENTS = [
    # id, rótulo, descrição curta, arquivo de requisitos, padrão
    ("base", "Núcleo", "cérebro, servidor, voz, busca, MCP", "base.txt", True),
    ("ui", "Janela e bandeja", "janela própria e ícone no relógio", "ui.txt", True),
    ("voice", "Microfone", "falar com a Flora", "voice.txt", True),
    ("vision", "Visão", "ver a tela e a câmera", "vision.txt", True),
    ("windows", "Controle do PC", "abrir apps, teclas, volume", "windows.txt", IS_WIN),
    ("discord", "Discord", "texto e chamadas de voz", "discord.txt", True),
    ("google", "Google", "Gmail e Agenda", "google.txt", True),
    ("browser", "Navegador oculto", "gerador de imagens Perchance (~150 MB)", "browser.txt", True),
    ("extras", "Extras", "PDF, Word, Excel, RSS, HomeKit (iPhone), MQTT, atalhos", "extras.txt", True),
    ("voice_local", "Whisper offline", "reconhecer voz sem internet (pesado)", "voice_local.txt", False),
]


def _ver_of(exe: str) -> tuple[int, int] | None:
    try:
        r = subprocess.run([exe, "-c", "import sys;print(sys.version_info[0],sys.version_info[1])"],
                           capture_output=True, text=True, timeout=15, creationflags=NOWIN)
        a, b = r.stdout.split()[:2]
        return int(a), int(b)
    except Exception:  # noqa: BLE001
        return None


def find_pythons() -> list[tuple[tuple[int, int], str]]:
    """Todos os Pythons que achar: launcher 'py', PATH, locais padrão do Windows."""
    cands: list[str] = []
    if not getattr(sys, "frozen", False):
        cands.append(sys.executable)
    if IS_WIN:
        try:
            r = subprocess.run(["py", "-0p"], capture_output=True, text=True, timeout=15, creationflags=NOWIN)
            for line in r.stdout.splitlines():
                m = re.search(r"([A-Za-z]:\\.*python[w]?\.exe)", line)
                if m:
                    cands.append(m.group(1).replace("pythonw.exe", "python.exe"))
        except Exception:  # noqa: BLE001
            pass
        la = os.environ.get("LOCALAPPDATA", "")
        for v in ("313", "312", "311", "310"):
            cands.append(str(Path(la) / "Programs" / "Python" / f"Python{v}" / "python.exe"))
            cands.append(f"C:\\Python{v}\\python.exe")
    for n in ("python3.12", "python3.13", "python3.11", "python3.10", "python3", "python"):
        p = shutil.which(n)
        if p:
            cands.append(p)
    seen, out = set(), []
    for c in cands:
        if c in seen or not Path(c).exists():
            continue
        seen.add(c)
        v = _ver_of(c)
        if v:
            out.append((v, c))
    return out


def pick_python(found: list | None = None) -> tuple[tuple[int, int], str] | None:
    found = found if found is not None else find_pythons()
    for want in SUPPORTED:
        for v, p in found:
            if v == want:
                return v, p
    return None


def install_python_winget(log: Log) -> bool:
    """Instala o Python 3.12 só para o usuário (sem admin), via winget."""
    if not IS_WIN or not shutil.which("winget"):
        return False
    log("Instalando o Python 3.12 (winget)… isso baixa ~25 MB")
    p = subprocess.Popen(["winget", "install", "-e", "--id", "Python.Python.3.12", "--scope", "user", "--silent",
                          "--accept-package-agreements", "--accept-source-agreements"],
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
                         creationflags=NOWIN)
    assert p.stdout
    for line in p.stdout:
        line = line.strip()
        if line and not set(line) <= set("-\\|/ █▒"):
            log(line)
    return p.wait() == 0


def run(cmd: list[str], log: Log, cwd: Path | None = None) -> int:
    log("$ " + " ".join(str(c) for c in cmd))
    p = subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                         encoding="utf-8", errors="replace", creationflags=NOWIN)
    assert p.stdout
    for line in p.stdout:
        line = line.rstrip()
        if line:
            log(line)
    return p.wait()


def req_lines(path: Path) -> list[str]:
    out = []
    for ln in path.read_text(encoding="utf-8").splitlines():
        ln = ln.split("#")[0].strip()
        if ln and not ln.startswith("-"):
            out.append(ln)
    return out


def pip_tolerant(py: str, req: Path, log: Log) -> list[str]:
    """Instala linha por linha. Primeiro só pacotes binários prontos (nunca compila nada);
    se não houver, tenta de novo permitindo código-fonte. Devolve os que falharam."""
    failed = []
    for line in req_lines(req):
        base = [py, "-m", "pip", "install", "--disable-pip-version-check", "--prefer-binary", line]
        if run(base[:5] + ["--only-binary=:all:"] + base[5:], log) == 0:
            continue
        log(f"(sem pacote pronto de {line}; tentando de outro jeito)")
        if run(base, log) != 0:
            failed.append(line)
    return failed


def make_venv(py: str, venv: Path, log: Log) -> Path:
    exe = venv / ("Scripts/python.exe" if IS_WIN else "bin/python")
    if exe.exists():
        v = _ver_of(str(exe))
        if v in SUPPORTED:
            return exe
        log("Ambiente antigo com Python incompatível: recriando.")
        shutil.rmtree(venv, ignore_errors=True)
    if run([py, "-m", "venv", str(venv)], log) != 0 or not exe.exists():
        raise RuntimeError("não foi possível criar o ambiente Python")
    return exe
