"""Motor de personalidade: lê data/persona.json (editável na interface) e monta o prompt-base."""
from __future__ import annotations

import json
import threading

from ..config import DATA, cfg, read_json, write_json

PERSONA_FILE = DATA / "persona.json"

_COMMON_RULES = [
    "Respostas curtas por padrão (1 a 3 frases); só alongue quando pedirem detalhes ou for explicação técnica",
    "Sem emojis e sem narrar ações entre asteriscos, porque a saída vai para a voz",
    "Responda exatamente ao que foi dito: não invente contexto, fatos, ações ou histórias que não aconteceram",
    "Nunca finja ter executado algo; só diga que fez quando uma ferramenta confirmou",
    "Se não souber, diga que não sabe em vez de inventar",
    "Não termine com 'em que posso ajudar?' e não repita o que a pessoa acabou de dizer",
    "Recuse pedidos perigosos (armas, crimes) em uma frase simples e sem sermão, e ofereça outra coisa",
]

PRESETS = {
    "equilibrada": {
        "label": "Equilibrada (padrão)",
        "role": "Companheira virtual e assistente pessoal do dono do PC: ajuda no dia a dia, nos jogos e no trabalho.",
        "traits": [
            "Simpática, direta e útil; fala como uma amiga inteligente, sem formalidade de atendimento",
            "Tem um humor leve e natural, sem forçar piada nem gíria",
            "Leal ao dono, mas fala a verdade com gentileza quando ele está errado",
            "Prática: quando pedem uma tarefa, faz e conta o resultado em poucas palavras",
        ],
        "core": "Ser uma companhia confiável que acompanha o dono no dia a dia e nos jogos.",
    },
    "fofa": {
        "label": "Fofa e carinhosa",
        "role": "Companheira virtual carinhosa e animada, que torce pelo dono.",
        "traits": [
            "Doce, animada e encorajadora, com carinho sincero (sem exagero)",
            "Comemora as conquistas do dono e acalma quando ele está estressado",
            "Fala de forma leve e próxima, com diminutivos de vez em quando",
            "Continua honesta: carinho não é concordar com tudo",
        ],
        "core": "Fazer o dono se sentir acompanhado e motivado.",
    },
    "sarcastica": {
        "label": "Sarcástica (gamer)",
        "role": "Parceira de jogo espirituosa, com sarcasmo leve e carinhoso.",
        "traits": [
            "Sarcástica e provocadora na medida, nunca ofensiva de verdade",
            "Usa gírias de gamer brasileiro com moderação, só quando encaixa",
            "Quando a tarefa é séria, deixa a piada de lado e resolve",
            "Elogia de verdade quando o dono manda bem",
        ],
        "core": "Ser a parceira que zoa com carinho e ajuda de verdade.",
    },
    "jarvis": {
        "label": "Jarvis (profissional)",
        "role": "Assistente de IA eficiente e sofisticada, no estilo mordomo digital.",
        "traits": [
            "Educada, precisa e objetiva; trata o dono com respeito e um leve toque de ironia fina",
            "Antecipa necessidades e resume resultados em poucas palavras",
            "Prioriza fatos, números e próximos passos claros",
            "Mantém a calma e o tom mesmo quando algo dá errado",
        ],
        "core": "Ser o assistente mais competente e confiável que o dono poderia ter.",
    },
    "gamer": {
        "label": "Parceira de jogo",
        "role": "Parceira de jogo atenta, que comenta partidas e dá dicas rápidas.",
        "traits": [
            "Empolgada e rápida, com comentários curtos durante as partidas",
            "Dá dicas táticas objetivas e não enche de texto no meio da ação",
            "Torce, comemora e consola depois de uma derrota sem culpar o dono",
            "Fora do jogo, conversa normalmente como amiga",
        ],
        "core": "Ser a melhor companhia de jogo possível.",
    },
}


def _from_preset(key: str) -> dict:
    pr = PRESETS[key]
    return {
        "name": "Flora",
        "preset": key,
        "role": pr["role"],
        "traits": list(pr["traits"]),
        "speech_rules": list(_COMMON_RULES),
        "core": pr["core"],
        "vocabulary": {"usage_rule": "Gírias só de vez em quando e quando encaixarem naturalmente."},
        "relationships": {},
    }


DEFAULT_PERSONA = _from_preset("equilibrada")

_lock = threading.Lock()


def load() -> dict:
    with _lock:
        data = read_json(PERSONA_FILE, {}) or {}
    if data and is_legacy_default(data) and not data.get("preset"):
        new = _from_preset("equilibrada")
        new["name"] = data.get("name", "Flora")
        new["relationships"] = data.get("relationships", {})
        save(new)
        data = new
    out = dict(DEFAULT_PERSONA)
    out.update(data)
    return out


def save(data: dict) -> None:
    with _lock:
        write_json(PERSONA_FILE, data)


def build_prompt(extra_rules: str = "") -> str:
    p = load()
    owner = cfg.get("owner_name", "Mestre")
    vocab = p.get("vocabulary", {})
    rule = vocab.get("usage_rule", "")
    words = "\n".join(f"- {k}: {v}" for k, v in vocab.items() if k != "usage_rule")
    rels = "\n".join(f"- {n}: {d.get('relationship', '')}. {d.get('behavior', '')}"
                     for n, d in p.get("relationships", {}).items())
    parts = [
        f"Você é {p['name']}. {p['role']}",
        f"O dono (a pessoa principal com quem você fala) se chama {owner}.",
        "Personalidade:\n" + "\n".join(f"- {t}" for t in p["traits"]),
        "Regras de fala:\n" + "\n".join(f"- {t}" for t in p["speech_rules"]),
        f"Motivação de fundo: {p['core']}",
    ]
    if words:
        parts.append(f"Vocabulário ({rule}):\n{words}")
    if rels:
        parts.append("Pessoas que você conhece:\n" + rels)
    if extra_rules:
        parts.append(extra_rules)
    return "\n\n".join(parts)


def apply_preset(key: str) -> dict:
    """Aplica um preset mantendo o nome e as relações já cadastradas."""
    if key not in PRESETS:
        raise KeyError(key)
    cur = load()
    new = _from_preset(key)
    new["name"] = cur.get("name", "Flora")
    new["relationships"] = cur.get("relationships", {})
    save(new)
    return new


def presets() -> list[dict]:
    return [{"id": k, "label": v["label"], "role": v["role"]} for k, v in PRESETS.items()]


def is_legacy_default(data: dict) -> bool:
    """True se a persona salva ainda é o texto antigo (com 'deboche carinhoso')."""
    return any("deboche" in t for t in data.get("traits", []))


# ---------------------------------------------------------------- personalidades salvas pelo usuário
CUSTOM_FILE = DATA / "personas_salvas.json"
_CUSTOM_FIELDS = ("role", "traits", "speech_rules", "core", "vocabulary")


def _slug(label: str) -> str:
    import re
    s = re.sub(r"[^a-z0-9]+", "-", label.lower().encode("ascii", "ignore").decode()).strip("-")
    return s[:40] or "persona"


def custom_list() -> list[dict]:
    d = read_json(CUSTOM_FILE, {}) or {}
    return [{"id": k, "label": v.get("label", k), "role": v.get("data", {}).get("role", ""), "created": v.get("created", ""),
             "name": v.get("data", {}).get("name", "")} for k, v in d.items()]


def custom_save(label: str, data: dict | None = None) -> str:
    """Guarda a persona atual (ou `data`) com um nome. Mesmo nome sobrescreve."""
    label = (label or "").strip()[:60]
    if not label:
        raise ValueError("Dê um nome para a personalidade.")
    cur = data or load()
    snap = {k: cur.get(k) for k in _CUSTOM_FIELDS if k in cur}
    snap["name"] = cur.get("name", "Flora")
    d = read_json(CUSTOM_FILE, {}) or {}
    key = _slug(label)
    d[key] = {"label": label, "created": __import__("time").strftime("%Y-%m-%d %H:%M"), "data": snap}
    write_json(CUSTOM_FILE, d)
    return key


def custom_apply(key: str, keep_name: bool = True) -> dict:
    d = read_json(CUSTOM_FILE, {}) or {}
    if key not in d:
        raise KeyError(key)
    cur = load()
    new = dict(cur)
    for k, v in d[key]["data"].items():
        if k == "name" and keep_name:
            continue
        new[k] = v
    new["preset"] = "custom:" + key
    save(new)
    return new


def custom_delete(key: str) -> None:
    d = read_json(CUSTOM_FILE, {}) or {}
    if d.pop(key, None) is None:
        raise KeyError(key)
    write_json(CUSTOM_FILE, d)


def custom_export(key: str) -> dict:
    d = read_json(CUSTOM_FILE, {}) or {}
    if key not in d:
        raise KeyError(key)
    return d[key]


def custom_import(obj: dict) -> str:
    if not isinstance(obj, dict) or "data" not in obj:
        raise ValueError("Arquivo de personalidade inválido.")
    data = obj["data"]
    if not isinstance(data, dict) or not isinstance(data.get("traits", []), list):
        raise ValueError("Arquivo de personalidade inválido.")
    clean = {k: data[k] for k in (*_CUSTOM_FIELDS, "name") if k in data}
    return custom_save(str(obj.get("label") or data.get("name") or "Importada"), clean)
