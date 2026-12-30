"""Gera um pacote de atualização da Flora.

Uso:
  python scripts/make_update.py --version 1.2.0 --name "Flora 1.2" --note "Voz nova" --pip segno --pip gTTS
Cria dist/flora-update-1.2.0.zip com todos os arquivos de flora/, requirements/, docs/, desktop/, installer/ e scripts/.
Use --only flora/app.py flora/server.py para um pacote pequeno só com alguns arquivos.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from flora.updater import ALLOWED_DIRS, ALLOWED_ROOT_FILES, safe_rel  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--version", required=True)
    ap.add_argument("--name", default="Atualização da Flora")
    ap.add_argument("--note", action="append", default=[])
    ap.add_argument("--pip", action="append", default=[])
    ap.add_argument("--min-version", default="")
    ap.add_argument("--remove", action="append", default=[])
    ap.add_argument("--no-restart", action="store_true")
    ap.add_argument("--migrate", help="arquivo .py com def migrate(ctx)")
    ap.add_argument("--only", nargs="*", help="só estes arquivos")
    ap.add_argument("--out", default=str(ROOT / "dist"))
    a = ap.parse_args()

    files: list[str] = []
    if a.only:
        files = [f.replace("\\", "/") for f in a.only]
    else:
        for d in sorted(ALLOWED_DIRS):
            base = ROOT / d
            if base.exists():
                for p in base.rglob("*"):
                    if p.is_file():
                        files.append(p.relative_to(ROOT).as_posix())
        # LICENSE/NOTICE só entram no Flora.zip completo: updaters antigos (<=1.3) não aceitam esses arquivos de raiz e avisariam "ignorado por segurança"
        files += [f for f in sorted(ALLOWED_ROOT_FILES) if (ROOT / f).exists() and f not in ("LICENSE", "NOTICE", "THIRD_PARTY_LICENSES.md", "Flora_esqueci_senha.bat")]
    files = [f for f in files if safe_rel(f) and "__pycache__" not in f and not f.endswith((".pyc", ".log"))
             and "/target/" not in f and "/node_modules/" not in f and "/dist/" not in f.replace("desktop/dist", "")]
    sums = {f: hashlib.sha256((ROOT / f).read_bytes()).hexdigest() for f in files}
    manifest = {"name": a.name, "version": a.version, "min_version": a.min_version, "notes": a.note, "pip": a.pip,
                "remove": a.remove, "restart": not a.no_restart, "sha256": sums}
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"flora-update-{a.version}.zip"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("manifest.json", json.dumps(manifest, indent=2, ensure_ascii=False))
        for f in files:
            z.write(ROOT / f, f)
        if a.migrate:
            z.write(a.migrate, "migrate.py")
    print(f"{path}  ({len(files)} arquivos, {path.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
