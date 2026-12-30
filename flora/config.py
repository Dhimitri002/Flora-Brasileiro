"""Configuração central: data/config.json + .env (chaves). Tudo editável pela interface."""
from __future__ import annotations

import copy
import json
import os
import re
import secrets
import threading
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

ROOT = Path(os.environ.get("FLORA_HOME") or Path(__file__).resolve().parents[1])
DATA = ROOT / "data"
DATA.mkdir(parents=True, exist_ok=True)
ENV_FILE = ROOT / ".env"
CONFIG_FILE = DATA / "config.json"
load_dotenv(ENV_FILE)

# Nomes de variáveis aceitos no .env (a interface só grava estes)
KEY_NAMES = [
    "GROQ_API_KEY", "GEMINI_API_KEY", "OPENROUTER_API_KEY", "CEREBRAS_API_KEY",
    "MISTRAL_API_KEY", "XAI_API_KEY", "HF_TOKEN", "NVIDIA_API_KEY", "GITHUB_MODELS_TOKEN", "SAMBANOVA_API_KEY",
    "TOGETHER_API_KEY", "ELEVENLABS_API_KEY", "OPENAI_API_KEY", "GOOGLE_TTS_API_KEY", "DEEPSEEK_API_KEY", "FIREWORKS_API_KEY", "COHERE_API_KEY",
    "CUSTOM_API_KEY_1", "CUSTOM_API_KEY_2", "CUSTOM_API_KEY_3",
    "DISCORD_BOT_TOKEN", "DISCORD_CLIENT_ID", "DISCORD_CLIENT_SECRET",
    "HORDE_API_KEY", "DEEPGRAM_API_KEY", "CF_ACCOUNT_ID", "CF_API_TOKEN", "POLLINATIONS_KEY", "HASS_TOKEN", "HUE_APP_KEY", "GIPHY_API_KEY", "TENOR_API_KEY", "TMDB_API_KEY", "MQTT_PASSWORD",
]


# ------------------------------------------------------------------ gravação segura (Windows-friendly)
def atomic_write(path: Path, text: str, backup: bool = True) -> None:
    """Grava num .tmp, força ir pro disco e troca. Tenta de novo se o Windows/antivírus segurar o arquivo.
    Mantém uma cópia .bak do conteúdo anterior para recuperar se algo corromper."""
    import time as _t
    path = Path(path)
    tmp = path.with_name(path.name + ".tmp")
    last: Exception | None = None
    for i in range(8):
        try:
            with open(tmp, "w", encoding="utf-8", newline="") as f:
                f.write(text)
                f.flush()
                try:
                    os.fsync(f.fileno())
                except OSError:
                    pass
            os.replace(tmp, path)
            if backup:
                try:
                    import shutil as _sh
                    _sh.copy2(path, path.with_name(path.name + ".bak"))   # .bak = último estado bom
                except OSError:
                    pass
            return
        except OSError as e:  # PermissionError no Windows quando outro processo está lendo
            last = e
            _t.sleep(0.15 * (i + 1))
    try:  # último recurso: grava direto
        path.write_text(text, encoding="utf-8")
    except OSError:
        raise last or OSError("falha ao gravar " + str(path))


def read_json(path: Path, default: Any = None) -> Any:
    """Lê JSON; se estiver corrompido tenta o .bak e guarda o arquivo ruim em vez de perder tudo."""
    import time as _t
    path = Path(path)
    for attempt in range(3):
        try:
            return json.loads(path.read_text(encoding="utf-8-sig"))
        except FileNotFoundError:
            break
        except (OSError, ValueError):
            _t.sleep(0.1)
    bak = path.with_name(path.name + ".bak")
    if path.exists():
        try:
            path.replace(path.with_name(f"{path.name}.corrompido-{int(_t.time())}"))
        except OSError:
            pass
    try:
        data = json.loads(bak.read_text(encoding="utf-8-sig"))
        return data
    except (OSError, ValueError):
        return default


def write_json(path: Path, obj: Any, indent: int | None = 2) -> None:
    atomic_write(path, json.dumps(obj, indent=indent, ensure_ascii=False))


DEFAULTS: dict[str, Any] = {
    "owner_name": "Mestre",
    "timezone": "America/Bahia",
    "language": "pt-BR",
    "llm": {
        # Cadeia de fallback: tenta de cima para baixo. Tudo com camada gratuita.
        "chain": [
            {"provider": "groq", "model": "llama-3.3-70b-versatile"},
            {"provider": "cerebras", "model": "llama-3.3-70b"},
            {"provider": "gemini", "model": "gemini-2.5-flash"},
            {"provider": "nvidia", "model": "meta/llama-3.3-70b-instruct"},
            {"provider": "sambanova", "model": "Meta-Llama-3.3-70B-Instruct"},
            {"provider": "openrouter", "model": "meta-llama/llama-3.3-70b-instruct:free"},
            {"provider": "github", "model": "openai/gpt-4.1-mini"},
            {"provider": "together", "model": "meta-llama/Llama-3.3-70B-Instruct-Turbo-Free"},
            {"provider": "mistral", "model": "mistral-small-latest"},
            {"provider": "ollama", "model": "llama3.2"},
        ],
        "custom_providers": [],
        "hedge_ms": 2200,
        "temperature": 0.8,
        "max_tokens": 500,
    },
    "vision": {
        "chain": [
            {"provider": "gemini", "model": "gemini-2.5-flash"},
            {"provider": "groq", "model": "meta-llama/llama-4-scout-17b-16e-instruct"},
            {"provider": "ollama", "model": "llava"},
        ],
        "screen_max_side": 1600, "jpeg_quality": 82, "monitor": "auto",
    },
    "stt": {"chain": ["gemini", "mistral", "cloudflare", "huggingface", "deepgram", "groq", "local"], "groq_model": "whisper-large-v3-turbo",
            "local_model": "small", "language": "pt", "filter_hallucinations": True},
    "tts": {"engine": "auto", "fallback": True, "chain": ["edge", "streamelements", "gtts", "system"], "voice": "pt-BR-FranciscaNeural", "rate": "+0%", "pitch": "+0Hz",
            "volume": 100, "emotion_prosody": True, "enabled": True, "gtts_lang": "pt", "gtts_tld": "com.br"},
    "image": {"engine": "auto", "model": "flux", "width": 1024, "height": 1024, "fallback": True, "nsfw": False, "order": ["local", "perchance", "horde", "pollinations", "together", "cloudflare", "huggingface"], "style": "geral", "horde_model": "auto", "local_url": "http://127.0.0.1:7860"},
    "voice": {"enabled": False, "wake_word": "flora", "wake_required": True,
              "wake_aliases": ["lora", "laura", "clara", "cora", "fora", "flor", "dora", "florinha"],
              "conversation_window_s": 25, "mic_device": None, "sensitivity": 2.6, "silence_s": 0.8,
              "wake_similarity": 0.8, "voice_max_tokens": 160,
              "barge_in": True, "barge_sens": 1.9, "barge_ms": 280},
    "vtuber": {"enabled": False, "host": "127.0.0.1", "port": 8001, "map": {}, "idle": True, "blink": True, "auto_gestures": True,
               "mouth_gain": 1.25, "lipsync_offset_ms": 90, "corner": "direita_baixo", "win_w": 420, "win_h": 640, "topmost": True},
    "stage": {"token": "", "scene": "quarto_rosa", "chat_style": "fofo", "spirit": "lobo", "spirit_name": "Haru", "spirit_color": "#9bdcff",
              "captions": True, "show_chat": True, "reply_mode": "mencoes", "reply_every_s": 9, "user_cooldown_s": 6, "ttl_s": 45,
              "title": "Live com a Flora", "transparent": False, "twitch_channel": "", "youtube_video": "", "chat_side": "esquerda",
              "show_orb": True},
    "web": {"host": "0.0.0.0", "port": 8787, "lan_access": True, "https": False, "token": ""},
    "discord": {
        "enabled": False,
        "owner_ids": [],                  # IDs de usuário que podem mandar Flora usar ferramentas
        "reply_to_mentions": True,
        "reply_to_name": True,            # responde quando alguém diz "flora" no texto
        "reply_in_dm": True,
        "allowed_channels": [],           # vazio = todos os canais onde ela está
        "voice_listen": True,
        "voice_wake_required": True,
        "stranger_tools": False,          # NUNCA deixe true se não confiar no servidor
        "free_channels": [],              # canais onde ela responde a TUDO (sem precisar chamar)
        "dm_strangers": False,            # responder DM de quem não é o dono
        "auto_join_voice": False,         # entra sozinha na call quando o dono entra
        "status_text": "conversando com você",
        "max_per_minute": 6,              # anti-spam por pessoa (o dono não tem limite)
    },
    "google": {"enabled": False},
    "mcp_servers": {},                    # ver docs/MCP.md e o catálogo na aba Integrações
    "permissions": {},                    # nome_da_ferramenta -> allow | ask | deny
    "telemetry": {"enabled": False, "consent_version": 0, "endpoint": "", "key": "", "machine_name": "", "collector_key": ""},
    "legal": {"accepted_version": "", "accepted_at": 0},
    "login": {"prompted": False, "reset_hour": 4},
    "account": {"email": ""},
    "console": {"shell": False},
    "homekit": {"enabled": False, "name": "Flora", "port": 51826, "switches": ["ouvindo", "jogo", "calada", "bom_dia", "boa_noite", "cinema", "vtuber", "palco", "travar_pc", "tocar_pausar", "proxima", "mutar", "olhar_tela", "calar_agora", "dancar", "volume"]},
    "engines": {"intent": True, "emotion": True, "thoughts": True, "memory": True, "initiative": False, "game": False},
    "thoughts": {"every_n_turns": 4},
    "initiative": {"min_idle_minutes": 20, "min_interval_minutes": 30},
    "game": {"interval_s": 60, "speak": True, "games": {}},
    "memory": {"history_turns": 14, "summarize_after": 30, "facts_every_n_turns": 6},
    "tools": {"max_rounds": 4, "allowed_folders": []},
    "location": {"city": ""},
    "intent": {"use_llm": True},
    "routines": {
        "jogo": [{"tool": "game_mode", "args": {"on": True}}, {"tool": "open_app", "args": {"name": "discord"}}],
        "foco": [{"tool": "media_control", "args": {"action": "mute"}}],
    },
    "avatar": {"overlay": False},
    "ui": {"theme": "violeta", "anim": True, "start_minimized": False, "autostart": False, "hotkeys": True, "hotkey_ptt": "ctrl+alt+space",
           "hotkey_show": "ctrl+alt+f"},
    "updates": {"keep_backups": 5},
    "code": {"workspace": "", "allow_run": True},
    "home": {"ha_url": "http://homeassistant.local:8123", "hue_bridge": "", "aliases": {}, "webhooks": {},
             "wled": {}, "mqtt": {"host": "", "port": 1883, "user": ""}, "macs": {}},
    "bot": {   # motor de bot do Discord (comandos estilo Loritta/Carl/Dyno/Mudae)
        "enabled": True, "prefix": "!", "slash": True, "economy": True, "xp": True, "games": True, "gifs": True,
        "gacha": True, "music": True, "moderation": True, "welcome": {}, "autorole": {}, "log_channel": {},
        "currency": "🌸", "daily": 500, "xp_cooldown_s": 45, "disabled_cmds": [], "ai_chat": True,
    },
}


def _merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict) and k not in ("mcp_servers", "permissions", "wled", "webhooks", "macs", "aliases"):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


class Config:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self.data: dict = {}
        self.load_failed = False
        self.load()

    def load(self) -> None:
        with self._lock:
            existed = CONFIG_FILE.exists()
            saved = read_json(CONFIG_FILE, None)
            if saved is None:
                saved = {}
                if existed:
                    self.load_failed = True   # não sobrescreve nada às cegas: o arquivo ruim foi guardado como .corrompido
            self.data = _merge(DEFAULTS, saved)
            if self.data.get("stt", {}).get("chain") in (["groq", "local"], ["groq"]):
                self.data["stt"]["chain"] = list(DEFAULTS["stt"]["chain"])     # Groq era o único: agora há reservas
            if not self.data["web"].get("token"):
                self.data["web"]["token"] = secrets.token_urlsafe(18)
                self.save()

    def save(self) -> None:
        with self._lock:
            atomic_write(CONFIG_FILE, json.dumps(self.data, indent=2, ensure_ascii=False))

    def get(self, path: str, default: Any = None) -> Any:
        cur: Any = self.data
        for part in path.split("."):
            if isinstance(cur, dict) and part in cur:
                cur = cur[part]
            else:
                return default
        return cur

    def set(self, path: str, value: Any, save: bool = True) -> None:
        with self._lock:
            parts = path.split(".")
            cur = self.data
            for p in parts[:-1]:
                cur = cur.setdefault(p, {})
            cur[parts[-1]] = value
            if save:
                self.save()

    def update(self, patch: dict) -> None:
        with self._lock:
            self.data = _merge(self.data, patch)
            self.save()


cfg = Config()


# ------------------------------------------------------------------ chaves (.env)
def get_keys(env_names: list[str]) -> list[str]:
    """Aceita várias chaves por variável, separadas por vírgula (rodízio automático)."""
    seen, out = set(), []
    for name in env_names:
        for v in re.split(r"[,;\s]+", os.getenv(name) or ""):
            if v and v not in seen:
                seen.add(v)
                out.append(v)
    return out


def set_key(name: str, value: str) -> None:
    if name not in KEY_NAMES:
        raise ValueError(f"variável não permitida: {name}")
    value = (value or "").strip().replace("\n", "")
    lines = ENV_FILE.read_text(encoding="utf-8").splitlines() if ENV_FILE.exists() else []
    done = False
    for i, ln in enumerate(lines):
        if re.match(rf"^\s*{re.escape(name)}\s*=", ln):
            lines[i] = f"{name}={value}"
            done = True
    if not done:
        lines.append(f"{name}={value}")
    atomic_write(ENV_FILE, "\n".join(lines) + "\n")
    os.environ[name] = value


def mask(value: str) -> str:
    if not value:
        return ""
    return value[:2] + "•••" if len(value) <= 10 else f"{value[:4]}•••{value[-3:]}"


def keys_status() -> dict:
    out = {}
    for n in KEY_NAMES:
        ks = get_keys([n])
        out[n] = {"count": len(ks), "preview": mask(ks[0]) if ks else ""}
    return out


def get_tz():
    """Fuso configurado. No Windows sem o pacote tzdata o ZoneInfo falha: cai para UTC-3 (Bahia não tem horário de verão)."""
    import datetime as _dt
    name = cfg.get("timezone", "America/Bahia") or "America/Bahia"
    try:
        from zoneinfo import ZoneInfo
        return ZoneInfo(name)
    except Exception:  # noqa: BLE001
        return _dt.timezone(_dt.timedelta(hours=-3), "BRT")
