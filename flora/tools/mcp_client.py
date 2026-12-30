"""Cliente MCP: conecta a servidores MCP (stdio) configurados em config.json -> mcp_servers
e registra as ferramentas deles no registro da Flora (nome: mcp_<servidor>_<ferramenta>).

Melhorias desta versão:
- cada servidor roda na sua própria tarefa: um que falha não derruba os outros, e todos sobem em paralelo;
- resolve 'npx'/'uvx' no Windows (npx.cmd, uv do próprio venv) e avisa claramente se falta Node.js;
- status detalhado por servidor (estado, ferramentas, erro) para a página de MCP;
- 'trust' por servidor: ask (confirma antes) | allow (livre). Ferramentas marcadas como somente leitura pelo servidor já nascem liberadas.
"""
from __future__ import annotations

import asyncio
import os
import shutil
import sys
import time
from pathlib import Path

from ..config import ROOT, cfg
from .registry import Tool

# Catálogo: cada item vira um cartão na página de MCP. "needs" = variáveis que precisam ser preenchidas.
CATALOG = {
    "fetch": {"cat": "Web", "command": "uvx", "args": ["mcp-server-fetch"], "desc": "Baixa e converte páginas web em texto", "trust": "allow"},
    "duckduckgo": {"cat": "Web", "command": "uvx", "args": ["duckduckgo-mcp-server"], "desc": "Busca no DuckDuckGo sem chave", "trust": "allow"},
    "playwright": {"cat": "Web", "command": "npx", "args": ["-y", "@playwright/mcp@latest", "--headless"], "desc": "Navegador oculto controlável (clicar, preencher, ler páginas)"},
    "chrome-devtools": {"cat": "Web", "command": "npx", "args": ["-y", "chrome-devtools-mcp@latest"], "desc": "Controla e depura o Chrome (DevTools)"},
    "brave-search": {"cat": "Web", "command": "npx", "args": ["-y", "@modelcontextprotocol/server-brave-search"], "env": {"BRAVE_API_KEY": ""},
                     "needs": {"BRAVE_API_KEY": "Chave grátis em brave.com/search/api"}, "desc": "Busca Brave", "trust": "allow"},
    "tavily": {"cat": "Web", "command": "npx", "args": ["-y", "tavily-mcp@latest"], "env": {"TAVILY_API_KEY": ""},
               "needs": {"TAVILY_API_KEY": "Chave grátis em tavily.com"}, "desc": "Busca e extração de páginas feitas para IA", "trust": "allow"},
    "youtube-transcript": {"cat": "Web", "command": "npx", "args": ["-y", "@kimtaeyoon83/mcp-server-youtube-transcript"], "desc": "Transcrição de vídeos do YouTube", "trust": "allow"},
    "arxiv": {"cat": "Web", "command": "uvx", "args": ["arxiv-mcp-server"], "desc": "Busca e lê artigos científicos do arXiv", "trust": "allow"},
    "filesystem": {"cat": "PC", "command": "npx", "args": ["-y", "@modelcontextprotocol/server-filesystem", "C:/Users/Public"],
                   "desc": "Ler e escrever arquivos nas pastas que você indicar (edite os argumentos)", "args_help": "Cada argumento depois do pacote é uma pasta liberada"},
    "desktop-commander": {"cat": "PC", "command": "npx", "args": ["-y", "@wonderwhy-er/desktop-commander@latest"], "desc": "Terminal, processos e edição de arquivos do PC"},
    "windows-cli": {"cat": "PC", "command": "npx", "args": ["-y", "@simonb97/server-win-cli"], "desc": "Terminal do Windows com limites de segurança"},
    "commands": {"cat": "PC", "command": "npx", "args": ["-y", "mcp-server-commands"], "desc": "Executa comandos de shell"},
    "everything-search": {"cat": "PC", "command": "uvx", "args": ["mcp-server-everything-search"], "desc": "Busca instantânea de arquivos (precisa do programa Everything)"},
    "markitdown": {"cat": "PC", "command": "uvx", "args": ["markitdown-mcp"], "desc": "Converte PDF, Word, Excel, PowerPoint e imagens em texto", "trust": "allow"},
    "excel": {"cat": "PC", "command": "uvx", "args": ["excel-mcp-server", "stdio"], "desc": "Ler e criar planilhas Excel"},
    "time": {"cat": "Utilidades", "command": "uvx", "args": ["mcp-server-time"], "desc": "Hora e fuso horário do mundo todo", "trust": "allow"},
    "calculator": {"cat": "Utilidades", "command": "uvx", "args": ["mcp-server-calculator"], "desc": "Cálculos matemáticos precisos", "trust": "allow"},
    "memory": {"cat": "Utilidades", "command": "npx", "args": ["-y", "@modelcontextprotocol/server-memory"], "desc": "Grafo de memória persistente", "trust": "allow"},
    "sequential-thinking": {"cat": "Utilidades", "command": "npx", "args": ["-y", "@modelcontextprotocol/server-sequential-thinking"], "desc": "Raciocínio passo a passo para problemas difíceis", "trust": "allow"},
    "context7": {"cat": "Programação", "command": "npx", "args": ["-y", "@upstash/context7-mcp"], "desc": "Documentação atualizada de bibliotecas", "trust": "allow"},
    "git": {"cat": "Programação", "command": "uvx", "args": ["mcp-server-git"], "desc": "Ler e operar repositórios Git"},
    "github": {"cat": "Programação", "command": "npx", "args": ["-y", "@modelcontextprotocol/server-github"], "env": {"GITHUB_PERSONAL_ACCESS_TOKEN": ""},
               "needs": {"GITHUB_PERSONAL_ACCESS_TOKEN": "Token em github.com/settings/tokens"}, "desc": "Repositórios, issues e PRs"},
    "sqlite": {"cat": "Programação", "command": "uvx", "args": ["mcp-server-sqlite", "--db-path", "data/mcp.db"], "desc": "Banco SQLite local"},
    "google-workspace": {"cat": "Produtividade", "command": "uvx", "args": ["workspace-mcp"], "env": {"GOOGLE_OAUTH_CLIENT_ID": "", "GOOGLE_OAUTH_CLIENT_SECRET": ""},
                         "needs": {"GOOGLE_OAUTH_CLIENT_ID": "Do seu projeto no Google Cloud", "GOOGLE_OAUTH_CLIENT_SECRET": "Do seu projeto no Google Cloud"},
                         "desc": "Gmail, Agenda, Drive, Docs (além das ferramentas nativas)"},
    "notion": {"cat": "Produtividade", "command": "npx", "args": ["-y", "@notionhq/notion-mcp-server"], "env": {"NOTION_TOKEN": ""},
               "needs": {"NOTION_TOKEN": "Integração em notion.so/my-integrations"}, "desc": "Páginas e bancos do Notion"},
    "obsidian": {"cat": "Produtividade", "command": "npx", "args": ["-y", "@bitbart/mcp-obsidian", "C:/Users/SEU_USUARIO/Documents/Obsidian"],
                 "desc": "Cofre do Obsidian (edite o caminho nos argumentos)"},
}


def _g(obj, *names, default=None):
    """Lê um campo que mudou de nome entre mcp 1.x (camelCase) e 2.x (snake_case)."""
    for n in names:
        v = getattr(obj, n, None)
        if v is not None:
            return v
    return default


def _venv_scripts() -> Path:
    return Path(sys.executable).parent


def resolve_command(command: str, args: list[str]) -> tuple[str, list[str], str]:
    """Devolve (comando, args, erro). Resolve npx/uvx/node no Windows e no venv da Flora."""
    cmd = command
    if command in ("uvx", "uv"):
        found = shutil.which("uvx") if command == "uvx" else shutil.which("uv")
        local = _venv_scripts() / (command + (".exe" if os.name == "nt" else ""))
        if found:
            return found, args, ""
        if local.exists():
            return str(local), args, ""
        try:
            import uv  # noqa: F401
            return sys.executable, ["-m", "uv", "tool", "run", *args] if command == "uvx" else ["-m", "uv", *args], ""
        except Exception:  # noqa: BLE001
            return command, args, "uv/uvx não instalado (rode o instalador de novo ou: pip install uv)"
    if command in ("npx", "npm", "node"):
        found = shutil.which(command) or shutil.which(command + ".cmd")
        if not found:
            return command, args, "Node.js não está instalado. Instale em nodejs.org (ou na página MCP: 'Instalar Node.js')."
        return found, args, ""
    found = shutil.which(command)
    if found:
        return found, args, ""
    if Path(command).exists():
        return command, args, ""
    return command, args, f"comando '{command}' não encontrado no PC"


def prerequisites() -> dict:
    node, uvx = shutil.which("node"), shutil.which("uvx") or (_venv_scripts() / ("uvx.exe" if os.name == "nt" else "uvx"))
    uvx_ok = bool(uvx and Path(str(uvx)).exists()) or bool(shutil.which("uvx"))
    if not uvx_ok:
        try:
            import uv  # noqa: F401
            uvx_ok = True
        except Exception:  # noqa: BLE001
            pass
    try:
        import mcp  # noqa: F401
        mcp_ok = True
    except Exception:  # noqa: BLE001
        mcp_ok = False
    return {"node": bool(node), "npx": bool(shutil.which("npx")), "uvx": uvx_ok, "mcp_package": mcp_ok}


class _Runner:
    """Mantém UM servidor MCP vivo dentro de uma única tarefa asyncio."""

    def __init__(self, mgr: "MCPManager", name: str, spec: dict) -> None:
        self.mgr, self.name, self.spec = mgr, name, spec
        self.stop_evt = asyncio.Event()
        self.ready = asyncio.Event()
        self.task: asyncio.Task | None = None
        self.sess = None

    def set(self, **kw) -> None:
        st = self.mgr.status.setdefault(self.name, {})
        st.update(kw)
        self.mgr.app.bus.emit("mcp", status=self.mgr.status)

    async def run(self) -> None:
        from contextlib import AsyncExitStack
        self.set(state="starting", error="", tools=[], since=time.time())
        cmd, args, err = resolve_command(self.spec.get("command", ""), list(self.spec.get("args", [])))
        if err:
            self.set(state="error", error=err)
            self.ready.set()
            return
        try:
            from mcp import ClientSession, StdioServerParameters
            from mcp.client.stdio import stdio_client
        except ImportError:
            self.set(state="error", error="pacote 'mcp' não instalado (rode o instalador e marque MCP)")
            self.ready.set()
            return
        env = {**os.environ, **{k: str(v) for k, v in (self.spec.get("env") or {}).items() if str(v)}}
        missing = [k for k, v in (self.spec.get("env") or {}).items() if not str(v) and k in (self.spec.get("needs") or CATALOG.get(self.name, {}).get("needs", {}))]
        if missing:
            self.set(state="error", error="falta preencher: " + ", ".join(missing))
            self.ready.set()
            return
        # pastas relativas (sqlite etc.) ficam dentro da pasta da Flora
        args = [str(ROOT / a) if a.startswith("data/") else a for a in args]
        try:
            async with AsyncExitStack() as stack:
                params = StdioServerParameters(command=cmd, args=args, env=env, cwd=str(ROOT))
                timeout = self.spec.get("timeout", 120 if cmd.endswith(("npx", "npx.cmd", "uvx", "uvx.exe")) or "uv" in cmd else 40)
                # Atenção: NÃO envolver enter_async_context em wait_for/fail_after (os escopos do anyio quebram).
                # O tempo de espera (npx baixando o pacote) cai no initialize(), que é só aguardar uma resposta.
                read, write = await stack.enter_async_context(stdio_client(params))
                sess = await stack.enter_async_context(ClientSession(read, write))
                await asyncio.wait_for(sess.initialize(), timeout)
                tools = (await sess.list_tools()).tools
                self.sess = sess
                names = []
                for t in tools:
                    names.append(self.mgr._register(self.name, sess, t, self.spec))
                self.set(state="ok", tools=names, error="")
                self.ready.set()
                await self.stop_evt.wait()
        except (asyncio.TimeoutError, TimeoutError):
            self.set(state="error", error="demorou demais para iniciar (na 1ª vez o npx/uvx baixa o pacote; tente de novo)")
        except BaseException as e:  # noqa: BLE001
            if isinstance(e, (KeyboardInterrupt, SystemExit)):
                raise
            import traceback
            traceback.print_exc()
            msg = str(e) or type(e).__name__
            while getattr(e, "exceptions", None):          # ExceptionGroup: mostra a causa real
                e = e.exceptions[0]
            msg = str(e) or type(e).__name__
            if "Connection closed" in msg:
                msg = "o servidor fechou ao iniciar: confira o comando, os argumentos e as variáveis (veja data/flora.log)"
            self.set(state="error", error=f"{type(e).__name__}: {msg[:200]}")
        finally:
            self.sess = None
            self.mgr.app.tools.remove_group_name(f"mcp:{self.name}")
            self.ready.set()
            if self.mgr.status.get(self.name, {}).get("state") == "ok":
                self.set(state="off", tools=[])


class MCPManager:
    def __init__(self, app) -> None:
        self.app = app
        self.runners: dict[str, _Runner] = {}
        self.status: dict[str, dict] = {}

    # ------------------------------------------------------------ ciclo de vida
    async def start(self) -> None:
        servers = {k: v for k, v in cfg.get("mcp_servers", {}).items() if v.get("enabled", True)}
        for name, spec in cfg.get("mcp_servers", {}).items():
            if not spec.get("enabled", True):
                self.status[name] = {"state": "off", "error": "", "tools": []}
        for name, spec in servers.items():
            await self.start_one(name, spec, wait=False)

    async def start_one(self, name: str, spec: dict | None = None, wait: bool = True) -> dict:
        spec = spec or cfg.get("mcp_servers", {}).get(name)
        if not spec:
            return {"state": "error", "error": "servidor não configurado"}
        await self.stop_one(name)
        r = _Runner(self, name, spec)
        self.runners[name] = r
        r.task = asyncio.create_task(r.run())
        if wait:
            try:
                await asyncio.wait_for(r.ready.wait(), spec.get("timeout", 130))
            except asyncio.TimeoutError:
                pass
        return self.status.get(name, {})

    async def stop_one(self, name: str) -> None:
        r = self.runners.pop(name, None)
        if r:
            r.stop_evt.set()
            if r.task:
                try:
                    await asyncio.wait_for(r.task, 8)
                except Exception:  # noqa: BLE001
                    r.task.cancel()
        self.app.tools.remove_group_name(f"mcp:{name}")

    async def stop(self) -> None:
        for n in list(self.runners):
            await self.stop_one(n)

    async def reload(self) -> None:
        await self.stop()
        self.status = {}
        await self.start()

    # ---------------------------------------------------------------- ferramentas
    def _register(self, server: str, sess, t, spec: dict) -> str:
        props = (_g(t, "inputSchema", "input_schema", default={}) or {}).get("properties", {})
        params = {k: (v.get("description") or v.get("type") or "")[:120] for k, v in props.items()}
        tname = f"mcp_{server}_{t.name}".replace("-", "_").replace(".", "_")

        async def call(**kwargs):
            res = await sess.call_tool(t.name, kwargs)
            text = "\n".join(getattr(c, "text", None) or f"[{getattr(c, 'type', 'conteúdo')}]" for c in res.content)
            if _g(res, "isError", "is_error", default=False):
                return "ERRO do servidor MCP: " + text[:600]
            return text[:6000]

        ann = getattr(t, "annotations", None)
        read_only = bool(_g(ann, "readOnlyHint", "read_only_hint", default=False)) if ann else False
        trust = spec.get("trust") or CATALOG.get(server, {}).get("trust") or "ask"
        risk = "safe" if (trust == "allow" or read_only) else "ask"
        self.app.tools.add(Tool(tname, (t.description or t.name)[:200].replace("\n", " "), params, call, risk=risk,
                                owner_only=True, group=f"mcp:{server}", source="mcp"))
        return tname

    def tools_of(self, server: str) -> list[dict]:
        return [{"name": t.name, "description": t.description, "permission": self.app.tools.permission(t)}
                for t in self.app.tools.tools.values() if t.group == f"mcp:{server}"]
