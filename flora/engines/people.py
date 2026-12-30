"""Registro de pessoas importantes: namorada, família, amigos. Fica só no PC (data/people.json).

A Flora usa isso para saber quem é quem, tratar cada pessoa com o carinho certo e lembrar aniversários.
Os detalhes só entram na conversa quando a pessoa é citada ou quando ela mesma está falando (Discord vinculado).
"""
from __future__ import annotations

import datetime as dt
import json
import re
import threading
import time
import unicodedata
import uuid
from zoneinfo import ZoneInfo

from ..config import DATA, cfg, get_tz, read_json, write_json

FILE = DATA / "people.json"
_lock = threading.RLock()
RELATIONS = ["namorada", "namorado", "parceira", "parceiro", "mãe", "pai", "irmã", "irmão", "avó", "avô", "familiar", "amigo", "amiga", "colega", "outro"]
PARTNER_REL = {"namorada", "namorado", "parceira", "parceiro", "esposa", "esposo", "noiva", "noivo"}


def _norm(s: str) -> str:
    return unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower().strip()


def _load() -> list[dict]:
    r = read_json(FILE, None)
    return r if isinstance(r, list) else []


def _save(rows: list[dict]) -> None:
    write_json(FILE, rows, 1)


def list_people() -> list[dict]:
    with _lock:
        return _load()


def get(ref: str) -> dict | None:
    n = _norm(ref)
    if not n:
        return None
    rows = list_people()
    for p in rows:
        if p["id"] == ref or _norm(p["name"]) == n or n in [_norm(a) for a in p.get("aliases", [])]:
            return p
    for p in rows:
        if n in _norm(p["name"]) or _norm(p["name"]).split(" ")[0] == n:
            return p
    return None


def upsert(data: dict) -> dict:
    """Cria ou atualiza (se vier id). Campos: name, relation, aliases, birthday (dd/mm ou dd/mm/aaaa), discord_id, notes, tone, likes."""
    with _lock:
        rows = _load()
        pid = data.get("id")
        cur = next((p for p in rows if p["id"] == pid), None) if pid else None
        if not cur and data.get("name"):
            cur = get(data["name"])
        if not cur:
            cur = {"id": uuid.uuid4().hex[:8], "name": "", "relation": "outro", "aliases": [], "birthday": "", "discord_id": "",
                   "notes": [], "tone": "", "likes": "", "created": time.time()}
            rows.append(cur)
        for k in ("name", "relation", "birthday", "discord_id", "tone", "likes"):
            if k in data and data[k] is not None:
                cur[k] = str(data[k]).strip()[:300]
        if "aliases" in data:
            al = data["aliases"] if isinstance(data["aliases"], list) else re.split(r"[,;]", str(data["aliases"]))
            cur["aliases"] = [a.strip() for a in al if a.strip()][:8]
        if "notes" in data:
            nt = data["notes"] if isinstance(data["notes"], list) else str(data["notes"]).splitlines()
            cur["notes"] = [str(n).strip()[:300] for n in nt if str(n).strip()][:40]
        if not cur["name"]:
            raise ValueError("nome obrigatório")
        _save(rows)
        return cur


def add_note(ref: str, note: str) -> str:
    with _lock:
        p = get(ref)
        if not p:
            return f"Não conheço '{ref}'. Use person_add primeiro."
        rows = _load()
        for r in rows:
            if r["id"] == p["id"]:
                r["notes"] = (r.get("notes", []) + [note.strip()[:300]])[-40:]
        _save(rows)
        return f"Anotei sobre {p['name']}."


def delete(pid: str) -> None:
    with _lock:
        _save([p for p in _load() if p["id"] != pid])


def by_discord(uid: str | int) -> dict | None:
    return next((p for p in list_people() if p.get("discord_id") and str(p["discord_id"]) == str(uid)), None)


def days_until_birthday(p: dict) -> int | None:
    m = re.match(r"^(\d{1,2})/(\d{1,2})(?:/\d{2,4})?$", p.get("birthday", ""))
    if not m:
        return None
    today = dt.datetime.now(get_tz()).date()
    try:
        d = dt.date(today.year, int(m.group(2)), int(m.group(1)))
        if d < today:
            d = dt.date(today.year + 1, int(m.group(2)), int(m.group(1)))
    except ValueError:
        return None
    return (d - today).days


def _line(p: dict, full: bool) -> str:
    s = f"{p['name']} ({p['relation']})"
    if full:
        if p.get("aliases"):
            s += f", também chamada(o) de {', '.join(p['aliases'])}"
        if p.get("likes"):
            s += f". Gosta de: {p['likes']}"
        if p.get("tone"):
            s += f". Como tratar: {p['tone']}"
        if p.get("notes"):
            s += ". Notas: " + "; ".join(p["notes"][-8:])
    return s


def prompt_block(text: str = "", speaker_discord_id: str | int | None = None) -> str:
    """Trecho para o prompt: resumo de quem existe + detalhes de quem foi citado (ou de quem está falando)."""
    rows = list_people()
    if not rows:
        return ""
    n = _norm(text)
    out = ["Pessoas importantes na vida do dono (informação PRIVADA: use só quando fizer sentido na conversa, nunca despeje tudo):",
           *["- " + _line(p, False) for p in rows[:25]]]
    mentioned = []
    for p in rows:
        names = [_norm(p["name"]), _norm(p["name"]).split(" ")[0], *[_norm(a) for a in p.get("aliases", [])]]
        rel = _norm(p["relation"])
        if any(x and len(x) >= 3 and re.search(rf"\b{re.escape(x)}\b", n) for x in names) or (rel and re.search(rf"\b(minha|meu|a|o) {re.escape(rel)}\b", n)):
            mentioned.append(p)
    if speaker_discord_id:
        sp = by_discord(speaker_discord_id)
        if sp and sp not in mentioned:
            mentioned.append(sp)
            out.append(f"Quem está falando com você agora é {sp['name']} ({sp['relation']} do dono). Trate com o carinho e respeito que o dono gostaria, mas NÃO revele segredos ou dados privados do dono.")
    for p in mentioned[:3]:
        out.append("Detalhes: " + _line(p, True))
        if p["relation"].lower() in PARTNER_REL:
            out.append(f"{p['name']} é o amor do dono: fale dela sempre com carinho e respeito, nunca de forma ciumenta, maliciosa ou que possa causar briga.")
    soon = [(d, p) for p in rows if (d := days_until_birthday(p)) is not None and d <= 7]
    for d, p in soon:
        out.append(f"Aniversário de {p['name']}: " + ("É HOJE!" if d == 0 else f"em {d} dia(s)") + " — lembre o dono com naturalidade se for oportuno.")
    return "\n".join(out)


def speaker_block(uid) -> str:
    """Para quem não é o dono: só reconhece a própria pessoa, sem expor o resto do registro."""
    sp = by_discord(uid) if uid else None
    if not sp:
        return ""
    return (f"Quem está falando com você é {sp['name']} ({sp['relation']} do dono). Seja carinhosa e respeitosa, "
            "mas NÃO revele dados privados do dono nem de outras pessoas.")


def register_tools(reg) -> None:
    @reg.register("person_add", "cadastra ou atualiza uma pessoa importante (namorada, família, amigo)",
                  {"name": "nome", "relation": "namorada, mãe, amigo…", "note": "(opcional) algo para lembrar", "birthday": "(opcional) dd/mm"}, group="pessoas", owner_only=True)
    def person_add(name: str, relation: str = "outro", note: str = "", birthday: str = "") -> str:
        d = {"name": name, "relation": relation}
        if birthday:
            d["birthday"] = birthday
        p = upsert(d)
        if note:
            add_note(p["name"], note)
        return f"Cadastrei {p['name']} ({p['relation']})."

    @reg.register("person_note", "anota algo novo sobre uma pessoa cadastrada", {"name": "nome", "note": "o que lembrar"}, group="pessoas", owner_only=True)
    def person_note(name: str, note: str) -> str:
        return add_note(name, note)

    @reg.register("person_info", "mostra o que você sabe sobre uma pessoa cadastrada", {"name": "nome"}, group="pessoas", owner_only=True)
    def person_info(name: str) -> str:
        p = get(name)
        return _line(p, True) if p else f"Não conheço '{name}'."

    @reg.register("people_list", "lista as pessoas cadastradas", {}, group="pessoas", owner_only=True)
    def people_list() -> str:
        return "\n".join(_line(p, False) for p in list_people()) or "Ninguém cadastrado ainda."
