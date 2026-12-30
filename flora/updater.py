"""Motor de atualizações: aplica um 'pacote de atualização' (.zip) sem perder nada.

Formato do pacote (zip):
  manifest.json   {"name","version","min_version","notes":[...],"pip":["pacote",...],"remove":["flora/velho.py"],"restart":true,
                   "sha256":{"flora/x.py":"..."}}
  flora/...       arquivos que substituem os do programa (mesma estrutura de pastas da instalação)
  requirements/, docs/, desktop/, installer/, scripts/ e alguns arquivos da raiz
  migrate.py      (opcional) roda uma vez depois de copiar: def migrate(ctx): ...

Nunca toca em data/ (configurações, memória, persona, chaves do Google), .env, venv/ e .git.
Antes de aplicar, guarda os arquivos antigos em data/backups/ (dá para voltar atrás em 1 clique).
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import zipfile
from pathlib import Path

from . import __version__
from .config import DATA, ROOT, cfg

BACKUPS = DATA / "backups"
INBOX = DATA / "updates"
HISTORY = INBOX / "history.json"
PENDING = ROOT / "update_pending.json"
ALLOWED_DIRS = {"flora", "requirements", "docs", "desktop", "installer", "scripts", "tools"}
ALLOWED_ROOT_FILES = {"README.md", "CHANGELOG.md", "Flora.bat", "Instalar_Flora.bat", "Flora_debug.bat", ".env.example",
                      "Atualizar_Flora.bat", "LEIA-ME-ATUALIZACAO.txt", "LICENSE", "NOTICE", "THIRD_PARTY_LICENSES.md", "Flora_esqueci_senha.bat"}
FORBIDDEN_PARTS = {"data", "venv", ".venv", ".git", "__pycache__", "node_modules", "target"}
log: list[str] = []
_lock = threading.Lock()
_pip_state = {"running": False, "log": [], "ok": None}


class UpdateError(Exception):
    pass


def vtuple(v: str) -> tuple:
    return tuple(int(x) for x in re.findall(r"\d+", v or "0")[:4]) or (0,)


def safe_rel(name: str) -> str | None:
    """Caminho relativo seguro dentro da instalação, ou None se não pode ser tocado."""
    n = name.replace("\\", "/").lstrip("/")
    if not n or n.endswith("/") or ".." in n.split("/") or re.match(r"^[A-Za-z]:", n):
        return None
    parts = n.split("/")
    if any(p in FORBIDDEN_PARTS for p in parts) or parts[-1] == ".env" or parts[-1].startswith(".env."):
        return None
    if len(parts) == 1:
        return n if n in ALLOWED_ROOT_FILES else None
    return n if parts[0] in ALLOWED_DIRS else None


def _read_manifest(z: zipfile.ZipFile) -> dict:
    try:
        m = json.loads(z.read("manifest.json").decode("utf-8-sig"))
    except KeyError:
        raise UpdateError("Esse zip não é um pacote de atualização da Flora (falta o manifest.json).")
    except ValueError:
        raise UpdateError("manifest.json inválido.")
    if not m.get("version"):
        raise UpdateError("manifest.json sem 'version'.")
    return m


def inspect(data: bytes) -> dict:
    """Lê o pacote e diz o que ele faria, sem alterar nada."""
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise UpdateError("Arquivo não é um .zip válido.")
    m = _read_manifest(z)
    files, skipped = [], []
    for info in z.infolist():
        n = info.filename
        if n in ("manifest.json", "migrate.py") or n.endswith("/"):
            continue
        rel = safe_rel(n)
        (files if rel else skipped).append(rel or n)
    cur = __version__
    warnings = []
    if m.get("min_version") and vtuple(cur) < vtuple(m["min_version"]):
        warnings.append(f"Este pacote exige a versão {m['min_version']} ou mais (você está na {cur}).")
    same = vtuple(m["version"]) == vtuple(cur)
    older = vtuple(m["version"]) < vtuple(cur)
    if same:
        warnings.append("Você já está nesta versão (dá para reaplicar para reparar arquivos).")
    if older:
        warnings.append("Este pacote é mais antigo que a versão instalada.")
    if skipped:
        warnings.append(f"{len(skipped)} arquivo(s) ignorado(s) pela proteção da Flora (só código, docs e instalador podem ser trocados; seus dados, chaves e config nunca). Isso é normal e não impede a atualização.")
    return {"name": m.get("name", "Atualização"), "version": m["version"], "current": cur, "notes": m.get("notes", []),
            "pip": m.get("pip", []), "restart": m.get("restart", True), "files": files, "skipped": skipped,
            "remove": [r for r in m.get("remove", []) if safe_rel(r)], "has_migrate": "migrate.py" in z.namelist(),
            "warnings": warnings, "blocked": bool(m.get("min_version") and vtuple(cur) < vtuple(m["min_version"]))}


def _history(entry: dict | None = None) -> list[dict]:
    INBOX.mkdir(parents=True, exist_ok=True)
    try:
        h = json.loads(HISTORY.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        h = []
    if entry:
        h.insert(0, entry)
        HISTORY.write_text(json.dumps(h[:50], indent=2, ensure_ascii=False), encoding="utf-8")
    return h


def backups() -> list[dict]:
    BACKUPS.mkdir(parents=True, exist_ok=True)
    out = []
    for p in sorted(BACKUPS.glob("backup-*.zip"), reverse=True):
        try:
            with zipfile.ZipFile(p) as z:
                meta = json.loads(z.read("_backup.json").decode("utf-8"))
        except Exception:  # noqa: BLE001
            meta = {}
        out.append({"id": p.stem, "size": p.stat().st_size, "ts": meta.get("ts", p.stat().st_mtime),
                    "from": meta.get("from", "?"), "to": meta.get("to", "?"), "files": len(meta.get("files", []))})
    return out


def _backup(rel_existing: list[str], rel_new: list[str], to_version: str) -> str:
    BACKUPS.mkdir(parents=True, exist_ok=True)
    bid = f"backup-{time.strftime('%Y%m%d-%H%M%S')}-v{__version__}"
    path = BACKUPS / f"{bid}.zip"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for rel in rel_existing:
            z.write(ROOT / rel, rel)
        # arquivos de dados importantes (pequenos) também entram: persona, config
        for extra in ("config.json", "persona.json"):
            f = DATA / extra
            if f.exists():
                z.write(f, f"_data/{extra}")
        z.writestr("_backup.json", json.dumps({"ts": time.time(), "from": __version__, "to": to_version,
                                               "files": rel_existing, "created": rel_new}, ensure_ascii=False))
    keep = int(cfg.get("updates.keep_backups", 5))
    for old in sorted(BACKUPS.glob("backup-*.zip"), reverse=True)[keep:]:
        try:
            old.unlink()
        except OSError:
            pass
    return bid


def apply(data: bytes, source: str = "upload") -> dict:
    """Aplica o pacote. Devolve o resumo; se algo falhar no meio, restaura o backup automaticamente."""
    with _lock:
        info = inspect(data)
        if info["blocked"]:
            raise UpdateError(info["warnings"][0])
        z = zipfile.ZipFile(io.BytesIO(data))
        m = _read_manifest(z)
        sums = m.get("sha256") or {}
        targets = {}
        for rel in info["files"]:
            raw = z.read(rel)
            if rel in sums and hashlib.sha256(raw).hexdigest() != sums[rel]:
                raise UpdateError(f"Arquivo corrompido no pacote: {rel}")
            targets[rel] = raw
        if not targets and not info["remove"]:
            raise UpdateError("O pacote não tem nenhum arquivo aplicável.")
        existing = [r for r in list(targets) + info["remove"] if (ROOT / r).is_file()]
        created = [r for r in targets if r not in existing]
        bid = _backup(existing, created, info["version"])
        written: list[str] = []
        try:
            for rel, raw in targets.items():
                dest = ROOT / rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                tmp = dest.with_name(dest.name + ".new")
                tmp.write_bytes(raw)
                os.replace(tmp, dest)
                written.append(rel)
            for rel in info["remove"]:
                try:
                    (ROOT / rel).unlink()
                except OSError:
                    pass
            if info["has_migrate"]:
                _run_migrate(z.read("migrate.py").decode("utf-8"), info)
        except Exception as e:  # noqa: BLE001
            _restore(bid)
            raise UpdateError(f"Falhou no meio ({e}). Restaurei a versão anterior automaticamente.")
        pip = [p for p in info["pip"] if re.match(r"^[A-Za-z0-9_.\-\[\],<>=!~ ]+$", p)]
        if pip:
            PENDING.write_text(json.dumps({"pip": pip, "ts": time.time()}), encoding="utf-8")
            run_pending()
        entry = {"ts": time.time(), "name": info["name"], "from": info["current"], "to": info["version"],
                 "files": len(written), "backup": bid, "source": source, "notes": info["notes"]}
        _history(entry)
        # aplica 'version' em tempo de execução só depois do restart; o arquivo flora/__init__.py já mudou
        return {**entry, "restart": info["restart"], "pip": pip}


def _run_migrate(code: str, info: dict) -> None:
    ns: dict = {"__name__": "flora_migrate"}
    exec(compile(code, "migrate.py", "exec"), ns)      # noqa: S102 - pacote enviado pelo próprio dono
    fn = ns.get("migrate")
    if callable(fn):
        fn({"root": ROOT, "data": DATA, "from": info["current"], "to": info["version"]})


def _restore(bid: str) -> int:
    path = BACKUPS / f"{bid}.zip"
    if not path.exists():
        raise UpdateError("Backup não encontrado.")
    n = 0
    with zipfile.ZipFile(path) as z:
        meta = json.loads(z.read("_backup.json").decode("utf-8"))
        for rel in meta.get("files", []):
            if safe_rel(rel):
                dest = ROOT / rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(z.read(rel))
                n += 1
        for rel in meta.get("created", []):          # arquivos que o pacote tinha criado
            if safe_rel(rel):
                try:
                    (ROOT / rel).unlink()
                except OSError:
                    pass
        for extra in ("config.json", "persona.json"):
            if f"_data/{extra}" in z.namelist():
                (DATA / extra).write_bytes(z.read(f"_data/{extra}"))
    return n


def rollback(bid: str) -> dict:
    with _lock:
        if not re.match(r"^backup-[\w\-.]+$", bid):
            raise UpdateError("id de backup inválido")
        n = _restore(bid)
        _history({"ts": time.time(), "name": "Reversão", "from": __version__, "to": "(backup)", "files": n, "backup": bid,
                  "source": "rollback", "notes": []})
        return {"restored": n, "restart": True}


# --------------------------------------------------------------- dependências
def run_pending() -> bool:
    """Instala os pacotes pip pedidos por uma atualização (em segundo plano, 1 a 1, tolerante)."""
    if not PENDING.exists() or _pip_state["running"]:
        return False
    try:
        pkgs = json.loads(PENDING.read_text(encoding="utf-8")).get("pip", [])
    except (OSError, ValueError):
        pkgs = []
    try:
        PENDING.unlink()
    except OSError:
        pass
    if not pkgs:
        return False
    _pip_state.update(running=True, log=[], ok=None)

    def work() -> None:
        ok = True
        py = sys.executable
        if py.lower().endswith("pythonw.exe"):
            py = py[:-5] + ".exe"
        for p in pkgs:
            _pip_state["log"].append(f"instalando {p}…")
            flags = 0x08000000 if os.name == "nt" else 0
            r = subprocess.run([py, "-m", "pip", "install", "--disable-pip-version-check", "-q", "--only-binary=:all:", p],
                               capture_output=True, text=True, creationflags=flags)
            if r.returncode != 0:
                r = subprocess.run([py, "-m", "pip", "install", "--disable-pip-version-check", "-q", p],
                                   capture_output=True, text=True, creationflags=flags)
            if r.returncode == 0:
                _pip_state["log"].append(f"  ok {p}")
            else:
                ok = False
                _pip_state["log"].append(f"  FALHOU {p}: {(r.stderr or r.stdout)[-160:].strip()}")
        _pip_state.update(running=False, ok=ok)

    threading.Thread(target=work, daemon=True, name="flora-pip").start()
    return True


def pip_status() -> dict:
    return {"running": _pip_state["running"], "ok": _pip_state["ok"], "log": _pip_state["log"][-12:],
            "pending": PENDING.exists()}


def history() -> list[dict]:
    return _history()


# --------------------------------------------------------------- reinício
def restart(delay: float = 1.0) -> None:
    """Relança a Flora e encerra este processo. O novo processo espera a porta liberar."""
    port = cfg.get("web.port", 8787)
    args = [a for a in sys.argv[1:]]
    exe = sys.executable
    code = (
        "import socket,subprocess,sys,time\n"
        f"time.sleep({delay})\n"
        f"end=time.time()+20\n"
        "while time.time()<end:\n"
        f"    s=socket.socket(); s.settimeout(0.4)\n"
        f"    r=s.connect_ex(('127.0.0.1',{port})); s.close()\n"
        "    if r!=0: break\n"
        "    time.sleep(0.4)\n"
        f"kw={{'cwd':{str(ROOT)!r}}}\n"
        "import os\n"
        "if os.name=='nt': kw['creationflags']=0x00000008|0x00000200|0x08000000\n"
        f"subprocess.Popen([{exe!r},'-m','flora',*{args!r}],**kw)\n"
    )
    kw: dict = {"cwd": str(ROOT)}
    if os.name == "nt":
        kw["creationflags"] = 0x00000008 | 0x00000200 | 0x08000000      # DETACHED | NEW_GROUP | NO_WINDOW
    else:
        kw["start_new_session"] = True
    subprocess.Popen([exe, "-c", code], **kw)

    def die() -> None:
        time.sleep(0.6)
        os._exit(0)
    threading.Thread(target=die, daemon=True).start()


def save_to_inbox(name: str, data: bytes) -> Path:
    INBOX.mkdir(parents=True, exist_ok=True)
    safe = re.sub(r"[^\w.\-]+", "_", name) or "update.zip"
    p = INBOX / safe
    p.write_bytes(data)
    return p


def inbox() -> list[dict]:
    """Pacotes soltos em data/updates/ (alternativa a enviar pela interface)."""
    INBOX.mkdir(parents=True, exist_ok=True)
    out = []
    for p in sorted(INBOX.glob("*.zip"), key=lambda x: x.stat().st_mtime, reverse=True):
        try:
            i = inspect(p.read_bytes())
            out.append({"file": p.name, "version": i["version"], "name": i["name"], "size": p.stat().st_size})
        except UpdateError:
            continue
    return out
