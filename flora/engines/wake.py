"""Palavra de ativação tolerante: 'Flora' também é ouvida como Lora, Laura, Clara, Fora...

detect(texto) -> (acordou, resto_da_frase_sem_o_nome)
"""
from __future__ import annotations

import difflib
import re
import unicodedata

from ..config import cfg
from . import persona


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFD", s.lower())
    return "".join(c for c in s if unicodedata.category(c) != "Mn")


def aliases() -> list[str]:
    name = _norm(persona.load()["name"])
    al = [_norm(a) for a in cfg.get("voice.wake_aliases", [])]
    return list(dict.fromkeys([name] + al))


def detect(text: str) -> tuple[bool, str]:
    words = re.findall(r"[\wÀ-ÿ']+", text)
    if not words:
        return False, text
    als = aliases()
    cut = cfg.get("voice.wake_similarity", 0.8)
    # procura o nome só no começo e logo depois de uma interjeição curta (oi/ei/fala/e aí)
    limit = min(len(words), 4)
    for i in range(limit):
        w = _norm(words[i])
        hit = w in als or (len(w) >= 4 and difflib.SequenceMatcher(None, w, als[0]).ratio() >= cut)
        if hit:
            rest = " ".join(words[i + 1:]).strip(" ,.!?;:-")
            return True, rest
    # nome em qualquer lugar da frase (palavra exata)
    for i, w in enumerate(words):
        if _norm(w) == als[0]:
            return True, " ".join(words[:i] + words[i + 1:]).strip()
    return False, text
