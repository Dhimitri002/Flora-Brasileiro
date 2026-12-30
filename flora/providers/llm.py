"""Router de LLM (formato OpenAI) com vários provedores, rodízio de chaves e *hedging*:
se o primeiro provedor demora, o próximo já é disparado em paralelo e vale quem responder primeiro.

Cadeia configurável (config.json -> llm.chain). Provedores personalizados em llm.custom_providers.
"""
from __future__ import annotations

import concurrent.futures as cf
import re
import threading
import time
from collections import deque
from typing import Optional

import requests

from ..config import cfg, get_keys

PROVIDERS: dict[str, dict] = {
    "groq": {"name": "Groq", "url": "https://api.groq.com/openai/v1", "env": ["GROQ_API_KEY"], "model": "llama-3.3-70b-versatile",
             "key_url": "https://console.groq.com/keys", "note": "Muito rápido. Grátis. Também faz voz→texto (Whisper)."},
    "cerebras": {"name": "Cerebras", "url": "https://api.cerebras.ai/v1", "env": ["CEREBRAS_API_KEY"], "model": "llama-3.3-70b",
                 "key_url": "https://cloud.cerebras.ai", "note": "O mais rápido. Camada grátis."},
    "gemini": {"name": "Google Gemini", "url": "https://generativelanguage.googleapis.com/v1beta/openai", "env": ["GEMINI_API_KEY"],
               "model": "gemini-2.5-flash", "key_url": "https://aistudio.google.com/apikey", "note": "Grátis. Entende imagens (ver tela/câmera)."},
    "nvidia": {"name": "NVIDIA NIM", "url": "https://integrate.api.nvidia.com/v1", "env": ["NVIDIA_API_KEY"],
               "model": "meta/llama-3.3-70b-instruct", "key_url": "https://build.nvidia.com/settings/api-keys",
               "note": "Créditos grátis para dev. Muitos modelos (Llama, Nemotron, DeepSeek…)."},
    "openrouter": {"name": "OpenRouter", "url": "https://openrouter.ai/api/v1", "env": ["OPENROUTER_API_KEY"],
                   "model": "meta-llama/llama-3.3-70b-instruct:free", "key_url": "https://openrouter.ai/keys",
                   "note": "Dezenas de modelos com sufixo :free."},
    "github": {"name": "GitHub Models", "url": "https://models.github.ai/inference", "env": ["GITHUB_MODELS_TOKEN"],
               "model": "openai/gpt-4.1-mini", "key_url": "https://github.com/settings/personal-access-tokens",
               "note": "Grátis com limite, usando token do GitHub (permissão models:read)."},
    "sambanova": {"name": "SambaNova", "url": "https://api.sambanova.ai/v1", "env": ["SAMBANOVA_API_KEY"],
                  "model": "Meta-Llama-3.3-70B-Instruct", "key_url": "https://cloud.sambanova.ai/apis", "note": "Rápido, camada grátis."},
    "together": {"name": "Together AI", "url": "https://api.together.xyz/v1", "env": ["TOGETHER_API_KEY"],
                 "model": "meta-llama/Llama-3.3-70B-Instruct-Turbo-Free", "key_url": "https://api.together.ai/settings/api-keys",
                 "note": "Tem modelos '-Free'."},
    "mistral": {"name": "Mistral", "url": "https://api.mistral.ai/v1", "env": ["MISTRAL_API_KEY"], "model": "mistral-small-latest",
                "key_url": "https://console.mistral.ai", "note": "Camada grátis experimental."},
    "huggingface": {"name": "Hugging Face", "url": "https://router.huggingface.co/v1", "env": ["HF_TOKEN"],
                    "model": "meta-llama/Llama-3.3-70B-Instruct", "key_url": "https://huggingface.co/settings/tokens",
                    "note": "Usa o mesmo token das imagens."},
    "cohere": {"name": "Cohere", "url": "https://api.cohere.ai/compatibility/v1", "env": ["COHERE_API_KEY"], "model": "command-r-plus",
               "key_url": "https://dashboard.cohere.com/api-keys", "note": "Chave trial grátis."},
    "fireworks": {"name": "Fireworks", "url": "https://api.fireworks.ai/inference/v1", "env": ["FIREWORKS_API_KEY"],
                  "model": "accounts/fireworks/models/llama-v3p3-70b-instruct", "key_url": "https://fireworks.ai/account/api-keys",
                  "note": "Créditos iniciais."},
    "deepseek": {"name": "DeepSeek", "url": "https://api.deepseek.com/v1", "env": ["DEEPSEEK_API_KEY"], "model": "deepseek-chat",
                 "key_url": "https://platform.deepseek.com/api_keys", "note": "Muito barato (não é grátis)."},
    "xai": {"name": "xAI Grok", "url": "https://api.x.ai/v1", "env": ["XAI_API_KEY"], "model": "grok-3-mini",
            "key_url": "https://console.x.ai", "note": "Pago."},
    "ollama": {"name": "Ollama (local)", "url": "http://localhost:11434/v1", "env": [], "no_key": True, "model": "llama3.2",
               "key_url": "https://ollama.com", "note": "100% grátis e offline, usa seu PC."},
    "lmstudio": {"name": "LM Studio (local)", "url": "http://localhost:1234/v1", "env": [], "no_key": True, "model": "local-model",
                 "key_url": "https://lmstudio.ai", "note": "Local: ligue o servidor no LM Studio."},
}
CUSTOM_KEYS = ["CUSTOM_API_KEY_1", "CUSTOM_API_KEY_2", "CUSTOM_API_KEY_3"]

_THINK = re.compile(r"<think>.*?</think>", re.S | re.I)


def all_providers() -> dict[str, dict]:
    """Embutidos + personalizados (config llm.custom_providers: [{id,name,url,key_slot,model}])."""
    out = dict(PROVIDERS)
    for c in cfg.get("llm.custom_providers", []) or []:
        cid = str(c.get("id", "")).strip().lower()
        if not cid or not c.get("url"):
            continue
        slot = CUSTOM_KEYS[int(c.get("key_slot", 1)) - 1] if str(c.get("key_slot", "")).isdigit() and 1 <= int(c["key_slot"]) <= 3 else None
        out[cid] = {"name": c.get("name") or cid, "url": str(c["url"]).rstrip("/"), "env": [slot] if slot else [],
                    "no_key": not slot, "model": c.get("model", ""), "key_url": "", "note": "Personalizado", "custom": True}
    return out


class LLMError(Exception):
    pass


class LLMRouter:
    def __init__(self) -> None:
        self._http = requests.Session()
        self._http.headers["User-Agent"] = "Flora/1.2"
        self._lock = threading.Lock()
        self._cool: dict[str, float] = {}      # chave -> liberado em
        self._pcool: dict[str, float] = {}     # provedor -> liberado em (queda de conexão)
        self._dead: set[str] = set()
        self._rr: dict[str, int] = {}
        self.last: dict = {}
        self.stats: dict[str, dict] = {}
        self.history: deque = deque(maxlen=40)   # (ts, provider, ms)
        self._pool = cf.ThreadPoolExecutor(max_workers=6, thread_name_prefix="llm")

    # --------------------------------------------------------------- helpers
    def available(self, provider: str) -> bool:
        p = all_providers().get(provider)
        return bool(p) and (bool(p.get("no_key")) or bool(get_keys(p["env"])))

    def _keys_for(self, provider: str) -> list[str]:
        p = all_providers()[provider]
        if p.get("no_key"):
            return [""]
        now = time.time()
        keys = [k for k in get_keys(p["env"]) if k not in self._dead and self._cool.get(k, 0) <= now]
        if len(keys) > 1:
            with self._lock:
                i = self._rr.get(provider, 0) % len(keys)
                self._rr[provider] = i + 1
            keys = keys[i:] + keys[:i]
        return keys

    def _stat(self, provider: str) -> dict:
        return self.stats.setdefault(provider, {"ok": 0, "err": 0, "last_error": "", "last_ms": 0})

    # ------------------------------------------------------------ uma etapa
    def _try(self, prov: str, model: str, messages: list, temperature: float, max_tokens: int, timeout: int) -> tuple[str, int]:
        P = all_providers()
        if prov not in P:
            raise LLMError(f"{prov}: provedor desconhecido")
        keys = self._keys_for(prov)
        if not keys:
            raise LLMError(f"{prov}: sem chave")
        err = ""
        for key in keys:
            headers = {"Content-Type": "application/json"}
            if key:
                headers["Authorization"] = f"Bearer {key}"
            body = {"model": model, "messages": messages, "temperature": temperature, "max_tokens": max_tokens}
            t0 = time.time()
            try:
                r = self._http.post(P[prov]["url"] + "/chat/completions", headers=headers, json=body, timeout=(6, timeout))
            except requests.RequestException as e:
                self._pcool[prov] = time.time() + 25           # não insiste num provedor sem conexão
                self._stat(prov)["err"] += 1
                raise LLMError(f"{prov}: sem conexão ({type(e).__name__})")
            ms = int((time.time() - t0) * 1000)
            if r.status_code == 200:
                try:
                    text = r.json()["choices"][0]["message"].get("content") or ""
                except (KeyError, IndexError, ValueError):
                    raise LLMError(f"{prov}: resposta inválida")
                st = self._stat(prov)
                st["ok"] += 1
                st["last_ms"] = ms
                self.last = {"provider": prov, "model": model, "ms": ms}
                self.history.append((time.time(), prov, ms))
                return _THINK.sub("", text).strip(), ms
            err = f"{prov}/{model}: {r.status_code} {r.text[:140]}"
            st = self._stat(prov)
            st["err"] += 1
            st["last_error"] = err
            if r.status_code in (401, 403) and key:
                self._dead.add(key)
                continue
            if r.status_code == 429 or r.status_code >= 500:
                wait = 30.0
                try:
                    wait = float(r.headers.get("retry-after") or 30)
                except ValueError:
                    pass
                if key:
                    self._cool[key] = time.time() + min(wait, 600)
                continue
            break  # 400/404: modelo errado -> próximo da cadeia
        raise LLMError(err or f"{prov}: falhou")

    # ------------------------------------------------------------------ chat
    def chat(self, messages: list, *, chain: Optional[list] = None, temperature: Optional[float] = None,
             max_tokens: Optional[int] = None, timeout: int = 40, hedge_ms: Optional[int] = None) -> str:
        chain = list(chain or cfg.get("llm.chain", []))
        temperature = cfg.get("llm.temperature", 0.8) if temperature is None else temperature
        max_tokens = max_tokens or cfg.get("llm.max_tokens", 500)
        hedge = (cfg.get("llm.hedge_ms", 2200) if hedge_ms is None else hedge_ms) / 1000.0
        now = time.time()
        P = all_providers()
        steps = [s for s in chain if s.get("provider") in P and self.available(s["provider"])]
        if not steps:
            raise LLMError("Nenhum provedor configurado. Coloque uma chave em IA e Voz.")
        ready = [s for s in steps if self._pcool.get(s["provider"], 0) <= now]
        steps = ready or steps
        errors: list[str] = []
        pending: set = set()
        nxt = 0
        deadline = time.time() + timeout + 8
        while True:
            if nxt < len(steps) and (not pending or True):
                s = steps[nxt]
                nxt += 1
                pending.add(self._pool.submit(self._try, s["provider"], s.get("model") or P[s["provider"]].get("model", ""),
                                              messages, temperature, max_tokens, timeout))
            done, pending = cf.wait(pending, timeout=hedge if nxt < len(steps) else max(0.1, deadline - time.time()),
                                    return_when=cf.FIRST_COMPLETED)
            for f in done:
                try:
                    return f.result()[0]
                except LLMError as e:
                    errors.append(str(e))
                except Exception as e:  # noqa: BLE001
                    errors.append(f"erro: {e}")
            if nxt >= len(steps) and not pending:
                break
            if time.time() > deadline:
                errors.append("tempo esgotado")
                break
            # se ninguém terminou dentro do tempo de hedge, o laço dispara o próximo provedor em paralelo
        raise LLMError("Nenhum provedor respondeu: " + " | ".join(errors[-6:]))

    def reset_cooldowns(self) -> None:
        getattr(self, "_pcool", {}).clear()
        self._cool.clear()
        self._dead.clear()

    # ---------------------------------------------------------------- modelos
    def list_models(self, provider: str) -> list[str]:
        p = all_providers()[provider]
        keys = self._keys_for(provider)
        headers = {"Authorization": f"Bearer {keys[0]}"} if keys and keys[0] else {}
        r = self._http.get(p["url"] + "/models", headers=headers, timeout=15)
        r.raise_for_status()
        j = r.json()
        items = j.get("data", j if isinstance(j, list) else [])
        ids = sorted({str(m.get("id", "")).replace("models/", "") for m in items if isinstance(m, dict) and m.get("id")})
        return [i for i in ids if not re.search(r"whisper|tts|embed|guard|moderation|transcribe|orpheus|rerank", i, re.I)]

    def test(self, provider: str) -> str:
        """Teste real: manda 'ok' ao modelo padrão do provedor e mede a latência."""
        p = all_providers().get(provider)
        if not p:
            return "provedor desconhecido"
        if not self.available(provider):
            return "sem chave"
        try:
            model = next((s.get("model") for s in cfg.get("llm.chain", []) if s.get("provider") == provider and s.get("model")), p.get("model"))
            _, ms = self._try(provider, model, [{"role": "user", "content": "Responda apenas: ok"}], 0.0, 8, 25)
            return f"ok · {ms} ms · {model}"
        except Exception as e:  # noqa: BLE001
            return str(e)[:220]

    def overview(self) -> list[dict]:
        out = []
        for pid, p in all_providers().items():
            out.append({"id": pid, "name": p["name"], "keys": len(get_keys(p["env"])) if p["env"] else None,
                        "no_key": bool(p.get("no_key")), "key_url": p.get("key_url", ""), "note": p.get("note", ""),
                        "model": p.get("model", ""), "env": p["env"][0] if p["env"] else "", "custom": bool(p.get("custom")),
                        "stats": self._stat(pid), "in_chain": any(s.get("provider") == pid for s in cfg.get("llm.chain", []))})
        return out
