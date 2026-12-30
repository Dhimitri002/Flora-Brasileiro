"""Programação: a Flora escreve, edita, roda e conserta código dentro de uma pasta de trabalho segura.

- Tudo fica em data/workspace (ou code.workspace): ela não escreve fora dela.
- code_task: gera o arquivo inteiro com um 'modo programador' do LLM, confere a sintaxe e tenta consertar sozinha.
- code_run: executa (pede confirmação) com tempo limite e captura a saída.
"""
from __future__ import annotations

import ast
import os
import re
import subprocess
import sys
from pathlib import Path

from ..config import DATA, cfg

TEXT_EXT = {".py", ".js", ".ts", ".html", ".css", ".json", ".md", ".txt", ".bat", ".ps1", ".sh", ".yaml", ".yml", ".toml", ".c", ".cpp",
            ".cs", ".java", ".rs", ".go", ".lua", ".gd", ".csv", ".ini", ".sql", ".xml"}
CODER_PROMPT = (
    "Você é um programador sênior. Escreva código COMPLETO, funcional, limpo e com comentários curtos em português. "
    "Responda com UM único bloco de código cercado por ``` contendo o arquivo inteiro (sem '...' nem trechos omitidos). "
    "Depois do bloco, no máximo 2 linhas explicando como usar. Prefira a biblioteca padrão; se precisar de pacote, avise."
)


def workspace() -> Path:
    w = Path(cfg.get("code.workspace") or (DATA / "workspace"))
    w.mkdir(parents=True, exist_ok=True)
    return w


def _safe(path: str) -> Path:
    p = (workspace() / path.replace("\\", "/").lstrip("/")).resolve()
    if workspace().resolve() not in p.parents and p != workspace().resolve():
        raise ValueError("Só posso mexer dentro da pasta de trabalho de código.")
    return p


def _python() -> str:
    exe = sys.executable
    return exe[:-5] + ".exe" if exe.lower().endswith("pythonw.exe") else exe


def check_syntax(path: Path) -> str:
    """'' se estiver ok; senão a mensagem de erro."""
    try:
        if path.suffix == ".py":
            ast.parse(path.read_text(encoding="utf-8"), str(path))
        elif path.suffix == ".json":
            import json
            json.loads(path.read_text(encoding="utf-8"))
    except SyntaxError as e:
        return f"{e.msg} (linha {e.lineno})"
    except ValueError as e:
        return str(e)
    return ""


def _extract(text: str) -> str:
    m = re.findall(r"```[\w+#-]*\n(.*?)```", text, re.S)
    if m:
        return max(m, key=len).strip("\n") + "\n"
    return text.strip() + "\n"


def register(reg) -> None:
    app = reg.app
    g = "programação"

    @reg.register("code_info", "mostra a pasta de trabalho de código e os arquivos nela", {}, group=g, owner_only=True)
    def code_info() -> str:
        w = workspace()
        files = [str(p.relative_to(w)) for p in sorted(w.rglob("*")) if p.is_file() and "__pycache__" not in p.parts][:80]
        return f"Pasta: {w}\n" + ("\n".join(files) if files else "(vazia)")

    @reg.register("code_read", "lê um arquivo da pasta de código", {"path": "caminho relativo"}, group=g, owner_only=True)
    def code_read(path: str) -> str:
        p = _safe(path)
        return p.read_text(encoding="utf-8", errors="replace")[:6000] if p.exists() else "Arquivo não existe."

    @reg.register("code_write", "cria/substitui um arquivo na pasta de código", {"path": "caminho relativo", "content": "conteúdo completo"},
                  group=g, owner_only=True)
    def code_write(path: str, content: str) -> str:
        p = _safe(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
        err = check_syntax(p)
        return f"Salvei {p}" + (f" (atenção, erro de sintaxe: {err})" if err else " (sintaxe ok)")

    @reg.register("code_edit", "troca um trecho de texto num arquivo de código", {"path": "caminho", "old": "trecho exato", "new": "novo trecho"},
                  group=g, owner_only=True)
    def code_edit(path: str, old: str, new: str) -> str:
        p = _safe(path)
        if not p.exists():
            return "Arquivo não existe."
        t = p.read_text(encoding="utf-8")
        if old not in t:
            return "Não achei esse trecho no arquivo."
        p.write_text(t.replace(old, new, 1), encoding="utf-8")
        err = check_syntax(p)
        return "Editado." + (f" Atenção, erro de sintaxe: {err}" if err else "")

    @reg.register("code_task", "ESCREVE um programa/script/página completo a partir de uma descrição e salva na pasta de código",
                  {"task": "o que o programa deve fazer", "filename": "nome do arquivo, ex. calculadora.py"}, group=g, owner_only=True)
    def code_task(task: str, filename: str = "") -> str:
        name = filename.strip() or "programa.py"
        p = _safe(name)
        existing = p.read_text(encoding="utf-8", errors="replace")[:6000] if p.exists() else ""
        msgs = [{"role": "system", "content": CODER_PROMPT},
                {"role": "user", "content": f"Arquivo: {name}\nTarefa: {task}" + (f"\n\nCódigo atual (melhore/altere conforme a tarefa):\n```\n{existing}\n```" if existing else "")}]
        last_err = ""
        for attempt in range(3):
            raw = app.llm.chat(msgs, temperature=0.2, max_tokens=3500, timeout=90)
            code = _extract(raw)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(code, encoding="utf-8")
            last_err = check_syntax(p)
            if not last_err:
                break
            msgs += [{"role": "assistant", "content": raw},
                     {"role": "user", "content": f"O código tem erro de sintaxe: {last_err}. Reescreva o arquivo inteiro corrigido."}]
        lines = code.count("\n")
        status = "sintaxe ok" if not last_err else f"ainda com erro: {last_err}"
        app.bus.emit("code", path=str(p), lines=lines)
        return f"Escrevi {name} ({lines} linhas, {status}) em {p}. Para testar use code_run."

    @reg.register("code_run", "executa um arquivo (.py .js .bat .ps1) da pasta de código e devolve a saída (30 s no máximo)",
                  {"path": "arquivo", "args": "(opcional) argumentos"}, group=g, owner_only=True, risk="ask")
    def code_run(path: str, args: str = "") -> str:
        if not cfg.get("code.allow_run", True):
            return "Executar código está desativado nas configurações."
        p = _safe(path)
        if not p.exists():
            return "Arquivo não existe."
        runner = {".py": [_python(), "-u"], ".js": ["node"], ".bat": ["cmd", "/c"], ".ps1": ["powershell", "-NoProfile", "-File"],
                  ".sh": ["bash"]}.get(p.suffix)
        if not runner:
            return f"Não sei executar arquivos {p.suffix}."
        try:
            r = subprocess.run([*runner, str(p), *([a for a in args.split()] if args else [])], cwd=str(p.parent), capture_output=True,
                               text=True, timeout=30, creationflags=0x08000000 if os.name == "nt" else 0)
        except subprocess.TimeoutExpired:
            return "Parou: passou de 30 segundos."
        except FileNotFoundError:
            return f"'{runner[0]}' não está instalado."
        out = (r.stdout or "")[-2500:]
        err = (r.stderr or "")[-1500:]
        return f"código de saída {r.returncode}\n" + (f"SAÍDA:\n{out}\n" if out else "") + (f"ERROS:\n{err}" if err else "")

    @reg.register("code_fix", "roda um arquivo e, se der erro, tenta consertar sozinha (até 3 vezes)", {"path": "arquivo"}, group=g, owner_only=True, risk="ask")
    def code_fix(path: str) -> str:
        p = _safe(path)
        for i in range(3):
            res = code_run(path)
            if "ERROS:" not in res or "Traceback" not in res and "Error" not in res:
                return f"Funcionou na tentativa {i + 1}.\n{res}"
            raw = app.llm.chat([{"role": "system", "content": CODER_PROMPT},
                                {"role": "user", "content": f"Este código deu erro. Conserte e devolva o arquivo inteiro.\n\nCÓDIGO:\n```\n{p.read_text(encoding='utf-8')[:6000]}\n```\n\nERRO:\n{res[-1500:]}"}],
                               temperature=0.2, max_tokens=3500, timeout=90)
            p.write_text(_extract(raw), encoding="utf-8")
        return "Não consegui consertar em 3 tentativas. Último resultado:\n" + code_run(path)

    @reg.register("code_install", "instala um pacote Python (pip) para os programas da pasta de código", {"package": "nome do pacote"},
                  group=g, owner_only=True, risk="ask")
    def code_install(package: str) -> str:
        if not re.match(r"^[A-Za-z0-9_.\-\[\]=<>!~]+$", package):
            return "Nome de pacote inválido."
        r = subprocess.run([_python(), "-m", "pip", "install", "--disable-pip-version-check", "-q", package], capture_output=True, text=True,
                           timeout=240, creationflags=0x08000000 if os.name == "nt" else 0)
        return "Instalado." if r.returncode == 0 else "Falhou: " + (r.stderr or r.stdout)[-300:]
