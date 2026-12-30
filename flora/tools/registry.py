"""Registro de ferramentas (nativas + MCP) com permissões e fila de confirmação.

Permissão por ferramenta (config.permissions): allow | ask | deny.
Padrão: risk="safe" -> allow; risk="ask" -> pede confirmação ao dono na interface.
"""
from __future__ import annotations

import asyncio
import inspect
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Callable

from ..config import cfg


@dataclass
class Tool:
    name: str
    description: str
    params: dict[str, str]
    fn: Callable
    risk: str = "safe"            # safe | ask
    owner_only: bool = False
    group: str = "geral"
    source: str = "nativa"        # nativa | mcp


@dataclass
class Ctx:
    source: str = "ui"            # ui | voice | discord | game
    is_owner: bool = True
    conv: str = "main"
    extra: dict = field(default_factory=dict)


class ToolRegistry:
    def __init__(self, app) -> None:
        self.app = app
        self.tools: dict[str, Tool] = {}
        self.pending: dict[str, dict] = {}

    # ----------------------------------------------------------- registro
    def register(self, name: str, description: str, params: dict | None = None, *, risk: str = "safe",
                 owner_only: bool = False, group: str = "geral", source: str = "nativa"):
        def deco(fn: Callable) -> Callable:
            self.tools[name] = Tool(name, description, params or {}, fn, risk, owner_only, group, source)
            return fn
        return deco

    def add(self, tool: Tool) -> None:
        self.tools[tool.name] = tool

    def remove_group(self, prefix: str) -> None:
        for n in [n for n in self.tools if n.startswith(prefix)]:
            del self.tools[n]

    def remove_group_name(self, group: str) -> None:
        for n in [n for n, t in self.tools.items() if t.group == group]:
            del self.tools[n]

    def permission(self, t: Tool) -> str:
        p = cfg.get("permissions", {}).get(t.name)
        if p in ("allow", "ask", "deny"):
            return p
        return "ask" if t.risk == "ask" else "allow"

    # ------------------------------------------------------------ catálogo
    def catalog(self, ctx: Ctx) -> str:
        lines = []
        for t in self.tools.values():
            if self.permission(t) == "deny":
                continue
            if t.owner_only and not ctx.is_owner:
                continue
            args = ", ".join(f"{k}: {v}" for k, v in t.params.items())
            lines.append(f"- {t.name}({args}) — {t.description}")
        return "\n".join(lines)

    CORE = ("web_search", "get_time", "open_app", "remember", "weather", "see_screen", "run_command", "find_tools", "wikipedia", "calculate",
            "media_control", "set_volume", "generate_image", "fetch_page")

    @staticmethod
    def _words(text: str) -> set[str]:
        import re
        import unicodedata
        t = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode().lower()
        stop = {"para", "como", "qual", "quais", "uma", "uns", "que", "por", "com", "dos", "das", "nos", "nas", "the", "and", "pra", "meu", "minha", "flora"}
        syn = {"email": "gmail mail", "emails": "gmail mail", "mail": "gmail", "agenda": "calendar", "evento": "calendar", "lembrete": "reminder alarm",
               "lembra": "reminder remember", "tarefa": "todo tasks", "tarefas": "todo tasks", "foto": "image camera screenshot", "imagem": "image",
               "musica": "media youtube", "video": "youtube", "tela": "screen screenshot", "volume": "volume", "luz": "home light", "casa": "home",
               "pasta": "file dir folder", "arquivo": "file read write", "baixar": "download", "noticia": "news rss", "noticias": "news rss",
               "preco": "price market", "cotacao": "currency market", "traduz": "translate", "traduzir": "translate", "senha": "password",
               "programa": "code app", "codigo": "code", "pesquisa": "search web", "pesquisar": "search web", "busca": "search web", "site": "fetch page browse"}
        for k, v in syn.items():
            if re.search(rf"\b{k}\b", t):
                t += " " + v
        out = set()
        for w in re.findall(r"[a-z0-9]{3,}", t):
            out.add(w)
            if len(w) > 5:
                out.add(w[:5])          # radical grosseiro: "mensagens" ~ "mensa"
        return out - stop

    def _score(self, t: Tool, q: set[str]) -> int:
        hay = self._words(f"{t.name.replace('_', ' ')} {t.description} {t.group} {' '.join(t.params)}")
        base = len(q & hay)
        name_words = self._words(t.name.replace("_", " "))
        return base + 2 * len(q & name_words)

    def select(self, ctx: Ctx, text: str, limit: int = 18) -> list[Tool]:
        """Escolhe só as ferramentas que combinam com o pedido (mandar as 140 de uma vez confunde o modelo e gasta o limite grátis)."""
        ok = [t for t in self.tools.values() if self.permission(t) != "deny" and (ctx.is_owner or not t.owner_only)]
        q = self._words(text)
        scored = sorted(((self._score(t, q), t) for t in ok), key=lambda x: -x[0])
        chosen = [t for sc, t in scored if sc > 0][:limit]
        names = {t.name for t in chosen}
        chosen += [self.tools[n] for n in self.CORE if n in self.tools and n not in names and n in {t.name for t in ok}]
        return chosen

    def catalog_for(self, ctx: Ctx, text: str) -> str:
        sel = self.select(ctx, text)
        lines = [f"- {t.name}({', '.join(f'{k}: {v}' for k, v in t.params.items())}) — {t.description}" for t in sel]
        # servidores MCP: resumo para ela saber o que existe mesmo quando nenhuma ferramenta deles foi escolhida
        mcp: dict[str, list[str]] = {}
        for t in self.tools.values():
            if t.source == "mcp" and self.permission(t) != "deny":
                mcp.setdefault(t.group.split(":", 1)[-1], []).append(t.name)
        if mcp:
            lines.append("Servidores MCP ligados (use find_tools para ver as ferramentas): " + "; ".join(f"{k} ({len(v)})" for k, v in mcp.items()))
        lines.append("Se a ferramenta que você precisa não está na lista, chame find_tools(query) para descobrir.")
        return "\n".join(lines)

    def find(self, query: str, ctx: Ctx | None = None, limit: int = 8) -> str:
        ctx = ctx or Ctx()
        q = self._words(query)
        ok = [t for t in self.tools.values() if self.permission(t) != "deny" and (ctx.is_owner or not t.owner_only)]
        hits = [t for sc, t in sorted(((self._score(t, q), t) for t in ok), key=lambda x: -x[0]) if sc > 0][:limit]
        if not hits:
            return "Nenhuma ferramenta combina. Tente outras palavras."
        return "\n".join(f"- {t.name}({', '.join(f'{k}: {v}' for k, v in t.params.items())}) — {t.description}" for t in hits)

    def public_list(self) -> list[dict]:
        return [{"name": t.name, "description": t.description, "params": t.params, "risk": t.risk,
                 "group": t.group, "source": t.source, "owner_only": t.owner_only,
                 "permission": self.permission(t)} for t in self.tools.values()]

    # ------------------------------------------------------------- execução
    async def _run(self, t: Tool, args: dict) -> str:
        if inspect.iscoroutinefunction(t.fn):
            res = await t.fn(**args)
        else:
            res = await asyncio.to_thread(t.fn, **args)
        text = res if isinstance(res, str) else str(res)
        return text[:6000]

    async def call(self, name: str, args: dict, ctx: Ctx) -> str:
        t = self.tools.get(name)
        if not t:
            return f"ERRO: ferramenta '{name}' não existe."
        perm = self.permission(t)
        if perm == "deny":
            return f"BLOQUEADO: a ferramenta '{name}' está desativada nas configurações."
        if (t.owner_only or t.risk == "ask") and not ctx.is_owner and not cfg.get("discord.stranger_tools"):
            return "BLOQUEADO: só o dono pode usar essa ferramenta."
        if not isinstance(args, dict):
            args = {}
        args = {k: v for k, v in args.items() if k in t.params or not t.params}
        if perm == "ask":
            pid = uuid.uuid4().hex[:8]
            self.pending[pid] = {"id": pid, "tool": name, "args": args, "ts": time.time(), "source": ctx.source}
            self.app.bus.emit("pending", item=self.pending[pid])
            return (f"PENDENTE: pedi autorização ao dono para executar '{name}'. Avise-o de forma curta e "
                    f"diga que vai executar assim que ele aprovar.")
        self.app.bus.emit("tool", name=name, args=args, source=ctx.source)
        try:
            return await self._run(t, args)
        except TypeError as e:
            return f"ERRO nos argumentos de {name}: {e}. Esperado: {t.params}"
        except Exception as e:  # noqa: BLE001
            return f"ERRO ao executar {name}: {type(e).__name__}: {e}"

    async def resolve(self, pid: str, approve: bool) -> str:
        item = self.pending.pop(pid, None)
        if not item:
            return "pedido não encontrado"
        self.app.bus.emit("pending_done", id=pid, approved=approve)
        if not approve:
            return "negado"
        t = self.tools.get(item["tool"])
        if not t:
            return "ferramenta sumiu"
        self.app.bus.emit("tool", name=t.name, args=item["args"], source="aprovado")
        try:
            out = await self._run(t, item["args"])
        except Exception as e:  # noqa: BLE001
            out = f"ERRO: {e}"
        self.app.bus.emit("message", role="system", text=f"Executado {t.name}: {out[:300]}", source="tool", conv="main")
        return out
