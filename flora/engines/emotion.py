"""Motor de emoções: vetor de sentimentos que reage ao que é dito e decai com o tempo.

Gera (1) um trecho de prompt para o tom da resposta e (2) uma expressão para o avatar.
"""
from __future__ import annotations

import re
import threading
import time

EMOTIONS = ["alegria", "tristeza", "raiva", "medo", "carinho", "curiosidade", "tedio", "energia"]
BASE = {"alegria": 0.5, "tristeza": 0.1, "raiva": 0.05, "medo": 0.05, "carinho": 0.5,
        "curiosidade": 0.5, "tedio": 0.15, "energia": 0.6}
HALF_LIFE_S = 600.0

# (regex, {emoção: delta})
RULES_USER = [
    (r"\b(obrigad|valeu|te amo|amo voc|fofa|linda|incr[ií]vel|perfeit|adorei|gostei|parab[eé]ns)", {"alegria": .25, "carinho": .25}),
    (r"\b(haha|kkk+|rs+|rsrs|lol)", {"alegria": .2, "energia": .1}),
    (r"\b(triste|chateado|cansado|sozinho|deprimid|ruim hoje|chorand)", {"tristeza": .25, "carinho": .2}),
    (r"\b(idiota|burra|inútil|inutil|cala a boca|odeio|lixo)", {"raiva": .3, "tristeza": .15, "alegria": -.2}),
    (r"\b(perdi|morri|lose|derrota|tiltei|que ódio|que odio)", {"raiva": .15, "tristeza": .1}),
    (r"\b(ganhei|venci|clutch|vitória|vitoria|ace|boa!)", {"alegria": .3, "energia": .25}),
    (r"\b(medo|assust|terror|susto|arrepi)", {"medo": .3, "energia": .15}),
    (r"\?", {"curiosidade": .06}),
    (r"\b(por que|como funciona|me explica|curioso)", {"curiosidade": .2}),
    (r"\b(bom dia|boa tarde|boa noite|oi|ol[aá]|e a[ií])\b", {"alegria": .08, "carinho": .08}),
    (r"\b(sono|dormir|entediado|tédio|tedio|nada pra fazer)", {"tedio": .25, "energia": -.2}),
]
RULES_SELF = [
    (r"\b(haha|kkk|rs)\b", {"alegria": .1}),
    (r"\b(desculpa|sinto muito)", {"tristeza": .05}),
]


class EmotionEngine:
    def __init__(self, bus) -> None:
        self.bus = bus
        self.state = dict(BASE)
        self._t = time.time()
        self._lock = threading.Lock()
        self.last_expression = "neutral"

    def _decay(self) -> None:
        now = time.time()
        f = 0.5 ** ((now - self._t) / HALF_LIFE_S)
        for k in EMOTIONS:
            self.state[k] = BASE[k] + (self.state[k] - BASE[k]) * f
        self._t = now

    def _apply(self, rules, text: str) -> None:
        low = text.lower()
        with self._lock:
            self._decay()
            for pat, deltas in rules:
                if re.search(pat, low):
                    for k, d in deltas.items():
                        self.state[k] = max(0.0, min(1.0, self.state[k] + d))
        self._publish()

    def on_user(self, text: str) -> None:
        self._apply(RULES_USER, text)

    def on_self(self, text: str) -> None:
        self._apply(RULES_SELF, text)

    def nudge(self, **deltas: float) -> None:
        with self._lock:
            self._decay()
            for k, d in deltas.items():
                if k in self.state:
                    self.state[k] = max(0.0, min(1.0, self.state[k] + d))
        self._publish()

    def snapshot(self) -> dict:
        with self._lock:
            self._decay()
            return {k: round(v, 2) for k, v in self.state.items()}

    def dominant(self) -> str:
        s = self.snapshot()
        # compara o desvio em relação ao normal: o que mais "saiu do lugar"
        return max(EMOTIONS, key=lambda k: s[k] - BASE[k] + (0.001 if k in ("alegria", "carinho") else 0))

    def expression(self) -> str:
        s = self.snapshot()
        if s["raiva"] > .5:
            return "angry"
        if s["tristeza"] > .5:
            return "sad"
        if s["medo"] > .5:
            return "surprised"
        if s["carinho"] > .8:
            return "love"
        if s["alegria"] > .7:
            return "happy"
        return "neutral"

    def prompt_snippet(self) -> str:
        s = self.snapshot()
        moods = []
        for k, label in (("alegria", "alegre"), ("tristeza", "meio pra baixo"), ("raiva", "irritada"),
                         ("medo", "assustada"), ("carinho", "carinhosa"), ("curiosidade", "curiosa"),
                         ("tedio", "entediada")):
            if s[k] >= 0.65:
                moods.append(f"bem {label}")
            elif s[k] >= 0.45 and k in ("alegria", "carinho", "curiosidade"):
                moods.append(label)
        energy = "com muita energia" if s["energia"] > .75 else "calma" if s["energia"] < .4 else ""
        desc = ", ".join(moods + ([energy] if energy else [])) or "tranquila"
        return f"Seu humor agora: {desc}. Deixe isso transparecer no tom, sem anunciar que tem um 'estado emocional'."

    def _publish(self) -> None:
        expr = self.expression()
        self.last_expression = expr
        self.bus.emit("emotion", state=self.snapshot(), expression=expr, dominant=self.dominant())
