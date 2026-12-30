"""Casa inteligente.

HomeKit: o Windows não tem como falar direto com acessórios HomeKit. O caminho que funciona de verdade é o
Home Assistant (grátis), que importa os acessórios HomeKit (integração "HomeKit Device"), além de Zigbee, Tuya,
Alexa, Google Home, TVs, etc. A Flora conversa com o Home Assistant pela API REST.
Também há atalhos diretos (sem Home Assistant): Philips Hue, WLED, Shelly, Tasmota, webhooks (IFTTT),
MQTT e Wake-on-LAN.
"""
from __future__ import annotations

import colorsys
import difflib
import json
import os
import re
import socket
import unicodedata

import requests

from ..config import cfg, get_keys

SECURE_DOMAINS = {"lock", "alarm_control_panel"}
SECURE_WORDS = ("garage", "garagem", "portao", "portão", "gate")

COLORS = {
    "vermelho": (255, 0, 0), "verde": (0, 200, 0), "azul": (0, 80, 255), "amarelo": (255, 210, 0), "laranja": (255, 120, 0),
    "roxo": (150, 40, 220), "rosa": (255, 90, 170), "branco": (255, 255, 255), "ciano": (0, 220, 220), "lilas": (190, 140, 255),
    "lilás": (190, 140, 255), "quente": (255, 170, 80), "fria": (190, 215, 255), "frio": (190, 215, 255),
}


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9 ]+", " ", s).strip()


def _rgb(color: str):
    c = _norm(color)
    if c in COLORS or color.lower() in COLORS:
        return COLORS.get(color.lower()) or COLORS[c]
    m = re.match(r"^#?([0-9a-f]{6})$", color.strip().lower())
    if m:
        h = m.group(1)
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
    return None


# ================================================================== Home Assistant
class HAError(Exception):
    pass


def _ha_base() -> str:
    return (cfg.get("home.ha_url") or "").rstrip("/")


def _ha(method: str, path: str, body: dict | None = None):
    token = (get_keys(["HASS_TOKEN"]) or [""])[0]
    base = _ha_base()
    if not base or not token:
        raise HAError("Home Assistant não configurado. Abra 'Casa' no app, coloque o endereço e o token (Perfil → Segurança → Tokens de longa duração).")
    try:
        r = requests.request(method, base + path, json=body, timeout=12,
                             headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    except requests.ConnectionError:
        raise HAError(f"Não consegui conectar em {base}. O Home Assistant está ligado e na mesma rede?")
    except requests.Timeout:
        raise HAError("O Home Assistant demorou demais para responder.")
    if r.status_code == 401:
        raise HAError("Token do Home Assistant inválido ou expirado.")
    if r.status_code >= 400:
        raise HAError(f"Home Assistant respondeu {r.status_code}: {r.text[:150]}")
    return r.json() if r.text else {}


def ha_states(domain: str = "", limit: int = 60) -> str:
    try:
        st = _ha("GET", "/api/states")
    except HAError as e:
        return str(e)
    rows = []
    for s in st:
        eid = s["entity_id"]
        if domain and not eid.startswith(domain.strip().rstrip(".") + "."):
            continue
        name = s.get("attributes", {}).get("friendly_name", eid)
        rows.append(f"{name} ({eid}): {s['state']}")
    if not rows:
        return "Nenhum dispositivo encontrado."
    return "\n".join(rows[: int(limit)]) + (f"\n… e mais {len(rows) - int(limit)}" if len(rows) > int(limit) else "")


def _find(query: str, states: list[dict], domains: tuple[str, ...] | None = None) -> dict | None:
    alias = (cfg.get("home.aliases") or {})
    q = _norm(query)
    for a, eid in alias.items():
        if _norm(a) == q:
            for s in states:
                if s["entity_id"] == eid:
                    return s
    best, score = None, 0.0
    for s in states:
        eid = s["entity_id"]
        if domains and eid.split(".")[0] not in domains:
            continue
        name = _norm(s.get("attributes", {}).get("friendly_name", eid))
        if q == name or q == eid:
            return s
        sc = difflib.SequenceMatcher(None, q, name).ratio()
        if q and (q in name or name in q):
            sc = max(sc, 0.82)
        words = set(q.split())
        if words and words <= set(name.split()):
            sc = max(sc, 0.9)
        if sc > score:
            best, score = s, sc
    return best if score >= 0.6 else None


def _is_secure(s: dict) -> bool:
    eid = s["entity_id"].lower()
    nm = _norm(s.get("attributes", {}).get("friendly_name", ""))
    return eid.split(".")[0] in SECURE_DOMAINS or any(w in eid or w in nm for w in SECURE_WORDS)


def _act(device: str, action: str, value: str = "", secure: bool = False) -> str:
    try:
        states = _ha("GET", "/api/states")
    except HAError as e:
        return str(e)
    s = _find(device, states)
    if not s:
        return f"Não achei '{device}' no Home Assistant. Diga 'listar dispositivos' para ver os nomes."
    eid = s["entity_id"]
    dom = eid.split(".")[0]
    name = s.get("attributes", {}).get("friendly_name", eid)
    if _is_secure(s) != secure:
        if secure:
            return f"'{name}' não é fechadura/portão/alarme; use home_control."
        return f"'{name}' é de segurança (fechadura, portão ou alarme). Use a ferramenta home_secure (ela pede a confirmação do dono)."
    a = _norm(action)
    v = str(value or "").strip()
    svc, data = None, {"entity_id": eid}
    on_words = ("ligar", "liga", "on", "acender", "acende", "ativar", "abrir", "abre", "open", "unlock", "destrancar", "destranca")
    off_words = ("desligar", "desliga", "off", "apagar", "apaga", "desativar", "fechar", "fecha", "close", "lock", "trancar", "tranca")
    if a in ("toggle", "alternar"):
        svc = "toggle"
    elif a in ("status", "estado", "ver"):
        at = s.get("attributes", {})
        extra = ", ".join(f"{k}={at[k]}" for k in ("brightness", "temperature", "current_temperature", "volume_level", "current_position") if k in at)
        return f"{name}: {s['state']}" + (f" ({extra})" if extra else "")
    elif a in ("brilho", "brightness", "dim"):
        svc, data["brightness_pct"] = "turn_on", max(1, min(100, int(float(v or 50))))
    elif a in ("cor", "color"):
        rgb = _rgb(v)
        if not rgb:
            return "Não entendi essa cor. Tente: vermelho, azul, rosa, quente… ou #ff8800."
        svc, data["rgb_color"] = "turn_on", list(rgb)
    elif a in ("temperatura", "temperature"):
        if dom == "climate":
            svc, data["temperature"] = "set_temperature", float(v)
        else:
            svc, data["color_temp_kelvin"] = "turn_on", int(float(v))
    elif a in ("volume",):
        svc, data["volume_level"] = "volume_set", max(0.0, min(1.0, float(v) / 100))
    elif a in ("pausar", "pause"):
        svc = "media_pause"
    elif a in ("tocar", "play"):
        svc = "media_play"
    elif a in ("proxima", "próxima", "next"):
        svc = "media_next_track"
    elif a in ("posicao", "posição", "position") and dom == "cover":
        svc, data["position"] = "set_cover_position", int(float(v))
    elif a in on_words:
        svc = {"cover": "open_cover", "lock": "unlock"}.get(dom, "turn_on")
        if dom == "alarm_control_panel":
            svc = "alarm_disarm"
    elif a in off_words:
        svc = {"cover": "close_cover", "lock": "lock"}.get(dom, "turn_off")
        if dom == "alarm_control_panel":
            svc = "alarm_arm_away"
    elif dom in ("scene", "script", "button", "automation"):
        svc = {"scene": "turn_on", "script": "turn_on", "button": "press", "automation": "trigger"}[dom]
    if not svc:
        return f"Não sei fazer '{action}' em {name}."
    if dom == "cover" and svc == "turn_on":
        svc = "open_cover"
    try:
        _ha("POST", f"/api/services/{dom}/{svc}", data)
    except HAError as e:
        return str(e)
    return f"Feito: {name} → {action}{(' ' + v) if v else ''}."


def home_control(device: str, action: str, value: str = "") -> str:
    return _act(device, action, value, secure=False)


def home_secure(device: str, action: str) -> str:
    return _act(device, action, "", secure=True)


def home_scene(name: str) -> str:
    try:
        states = _ha("GET", "/api/states")
    except HAError as e:
        return str(e)
    s = _find(name, [x for x in states if x["entity_id"].split(".")[0] in ("scene", "script")], ("scene", "script"))
    if not s:
        return f"Não achei cena ou script '{name}'."
    dom = s["entity_id"].split(".")[0]
    try:
        _ha("POST", f"/api/services/{dom}/turn_on", {"entity_id": s["entity_id"]})
    except HAError as e:
        return str(e)
    return f"Cena '{s['attributes'].get('friendly_name', name)}' ativada."


def home_sensors(query: str = "") -> str:
    """Temperatura, umidade, energia, portas abertas etc."""
    try:
        st = _ha("GET", "/api/states")
    except HAError as e:
        return str(e)
    q = _norm(query)
    out = []
    for s in st:
        if s["entity_id"].split(".")[0] not in ("sensor", "binary_sensor", "weather", "climate"):
            continue
        at = s.get("attributes", {})
        name = at.get("friendly_name", s["entity_id"])
        if q and q not in _norm(name) and q not in _norm(str(at.get("device_class", ""))):
            continue
        out.append(f"{name}: {s['state']}{at.get('unit_of_measurement', '') and ' ' + at['unit_of_measurement']}")
    return "\n".join(out[:30]) or "Nenhum sensor encontrado."


def ha_call(domain: str, service: str, entity_id: str = "", data_json: str = "") -> str:
    """Avançado: chama qualquer serviço do Home Assistant."""
    if domain in SECURE_DOMAINS:
        return "Fechaduras e alarmes só pela ferramenta de segurança."
    body = {}
    if entity_id:
        body["entity_id"] = entity_id
    if data_json:
        try:
            body.update(json.loads(data_json))
        except ValueError:
            return "data_json não é um JSON válido."
    try:
        _ha("POST", f"/api/services/{domain}/{service}", body)
    except HAError as e:
        return str(e)
    return f"Serviço {domain}.{service} chamado."


def ha_test() -> dict:
    try:
        r = _ha("GET", "/api/config")
        n = len(_ha("GET", "/api/states"))
        return {"ok": True, "name": r.get("location_name"), "version": r.get("version"), "entities": n}
    except HAError as e:
        return {"ok": False, "error": str(e)}


# ================================================================== Philips Hue (direto, sem Home Assistant)
def _hue():
    bridge = cfg.get("home.hue_bridge")
    key = (get_keys(["HUE_APP_KEY"]) or [""])[0]
    if not bridge:
        try:
            r = requests.get("https://discovery.meethue.com", timeout=6).json()
            bridge = r[0]["internalipaddress"] if r else ""
        except Exception:  # noqa: BLE001
            bridge = ""
    if not bridge or not key:
        raise HAError("Hue não configurado: informe o IP da bridge, aperte o botão dela e use 'Parear Hue' na aba Casa.")
    return f"http://{bridge}/api/{key}"


def hue_pair(bridge: str) -> str:
    """Aperte o botão da bridge antes de chamar."""
    r = requests.post(f"http://{bridge}/api", json={"devicetype": "flora#pc"}, timeout=8).json()
    if r and "success" in r[0]:
        from ..config import set_key
        set_key("HUE_APP_KEY", r[0]["success"]["username"])
        cfg.set("home.hue_bridge", bridge)
        return "Hue pareada!"
    return "Aperte o botão da bridge Hue e tente de novo em até 30 segundos."


def hue_set(light: str, action: str = "on", value: str = "") -> str:
    try:
        base = _hue()
        lights = requests.get(base + "/lights", timeout=8).json()
    except HAError as e:
        return str(e)
    except Exception as e:  # noqa: BLE001
        return f"Hue não respondeu: {e}"
    q, hit = _norm(light), None
    for lid, l in lights.items():
        if q in ("todas", "tudo", "all") or q in _norm(l.get("name", "")):
            hit = hit or []
            hit.append(lid)
    if not hit:
        return f"Não achei a luz '{light}'."
    a = _norm(action)
    body: dict = {}
    if a in ("on", "ligar", "liga"):
        body = {"on": True}
    elif a in ("off", "desligar", "desliga"):
        body = {"on": False}
    elif a in ("brilho", "brightness"):
        body = {"on": True, "bri": max(1, min(254, int(float(value or 50) * 2.54)))}
    elif a in ("cor", "color"):
        rgb = _rgb(value)
        if not rgb:
            return "Não entendi essa cor."
        h, s, v = colorsys.rgb_to_hsv(*(c / 255 for c in rgb))
        body = {"on": True, "hue": int(h * 65535), "sat": int(s * 254), "bri": max(60, int(v * 254))}
    else:
        return "Ações: on, off, brilho, cor."
    for lid in hit:
        requests.put(f"{base}/lights/{lid}/state", json=body, timeout=8)
    return f"Hue: {len(hit)} luz(es) → {action} {value}".strip()


# ================================================================== WLED / Shelly / Tasmota / webhook / MQTT / WoL
def wled(device: str, action: str = "on", value: str = "") -> str:
    ips = cfg.get("home.wled") or {}
    ip = ips.get(device) or ips.get(_norm(device)) or (device if re.match(r"^[\d.]+$", device) else "")
    if not ip:
        return f"WLED '{device}' não cadastrado (aba Casa → WLED)."
    a = _norm(action)
    body: dict = {}
    if a in ("on", "ligar"):
        body = {"on": True}
    elif a in ("off", "desligar"):
        body = {"on": False}
    elif a in ("brilho", "brightness"):
        body = {"on": True, "bri": int(float(value or 50) * 2.55)}
    elif a in ("cor", "color"):
        rgb = _rgb(value)
        if not rgb:
            return "Não entendi essa cor."
        body = {"on": True, "seg": [{"col": [list(rgb)]}]}
    elif a in ("efeito", "preset"):
        body = {"on": True, "ps": int(value or 1)}
    else:
        return "Ações: on, off, brilho, cor, preset."
    try:
        requests.post(f"http://{ip}/json/state", json=body, timeout=6).raise_for_status()
    except Exception as e:  # noqa: BLE001
        return f"WLED não respondeu: {e}"
    return f"WLED {device}: {action} {value}".strip()


def plug(ip: str, action: str = "toggle") -> str:
    """Tomada inteligente com firmware Shelly ou Tasmota (na rede local)."""
    on = {"on": "on", "ligar": "on", "off": "off", "desligar": "off", "toggle": "toggle"}.get(_norm(action), "toggle")
    try:
        r = requests.get(f"http://{ip}/rpc/Shelly.GetDeviceInfo", timeout=3)
        if r.ok:
            requests.get(f"http://{ip}/rpc/Switch.Set?id=0&on={'true' if on == 'on' else 'false'}" if on != "toggle"
                         else f"http://{ip}/rpc/Switch.Toggle?id=0", timeout=5)
            return f"Shelly {ip}: {on}."
    except Exception:  # noqa: BLE001
        pass
    try:
        cmd = {"on": "Power On", "off": "Power Off", "toggle": "Power Toggle"}[on]
        r = requests.get(f"http://{ip}/cm", params={"cmnd": cmd}, timeout=5)
        r.raise_for_status()
        return f"Tasmota {ip}: {on}."
    except Exception as e:  # noqa: BLE001
        return f"Não consegui falar com {ip}: {e}"


def webhook_call(name: str, value: str = "") -> str:
    hooks = cfg.get("home.webhooks") or {}
    key = next((k for k in hooks if _norm(k) == _norm(name)), None)
    if not key:
        return f"Webhook '{name}' não existe. Cadastrados: {', '.join(hooks) or 'nenhum'}."
    h = hooks[key]
    url = str(h.get("url", "")).replace("{value}", value)
    if not url.startswith(("http://", "https://")):
        return "URL inválida no webhook."
    try:
        r = requests.request(h.get("method", "POST"), url, data=(h.get("body") or "").replace("{value}", value) or None, timeout=10)
    except Exception as e:  # noqa: BLE001
        return f"Webhook falhou: {e}"
    return f"Webhook '{key}' respondeu {r.status_code}."


def mqtt_publish(topic: str, payload: str = "") -> str:
    try:
        import paho.mqtt.publish as pub
    except ImportError:
        return "Falta a biblioteca 'paho-mqtt' (pip install paho-mqtt)."
    m = cfg.get("home.mqtt") or {}
    if not m.get("host"):
        return "MQTT não configurado (aba Casa)."
    auth = {"username": m["user"], "password": (get_keys(["MQTT_PASSWORD"]) or [""])[0]} if m.get("user") else None
    try:
        pub.single(topic, payload, hostname=m["host"], port=int(m.get("port", 1883)), auth=auth)
    except Exception as e:  # noqa: BLE001
        return f"MQTT falhou: {e}"
    return f"Publicado em {topic}."


def wake_on_lan(device: str) -> str:
    macs = cfg.get("home.macs") or {}
    mac = macs.get(device) or macs.get(_norm(device)) or device
    mac = re.sub(r"[^0-9a-fA-F]", "", mac)
    if len(mac) != 12:
        return f"MAC inválido. Cadastre em Casa → Wake-on-LAN (cadastrados: {', '.join(macs) or 'nenhum'})."
    pkt = bytes.fromhex("ff" * 6 + mac * 16)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        s.sendto(pkt, ("255.255.255.255", 9))
    return f"Pacote enviado para acordar {device}."


def ping_host(host: str) -> str:
    if not re.match(r"^[A-Za-z0-9_.\-]+$", host):
        return "Endereço inválido."
    import subprocess
    flag = "-n" if os.name == "nt" else "-c"
    try:
        r = subprocess.run(["ping", flag, "2", host], capture_output=True, text=True, timeout=12,
                           creationflags=0x08000000 if os.name == "nt" else 0)
    except Exception as e:  # noqa: BLE001
        return f"Ping falhou: {e}"
    return f"{host} está {'respondendo' if r.returncode == 0 else 'sem resposta'}."


def register(reg) -> None:
    def R(name, desc, params, fn, **kw):
        reg.register(name, desc, params, **kw)(fn)

    R("home_list", "lista dispositivos da casa (luzes, tomadas, TV, sensores) no Home Assistant/HomeKit",
      {"domain": "(opcional) light, switch, media_player, climate, cover, sensor", "limit": "máximo"}, ha_states, group="casa", owner_only=True)
    R("home_control", "liga/desliga/ajusta um dispositivo da casa pelo nome (ex. luz da sala, ar condicionado, TV)",
      {"device": "nome do dispositivo", "action": "ligar, desligar, alternar, brilho, cor, temperatura, volume, pausar, tocar, abrir, fechar, status",
       "value": "(opcional) valor: 0-100, cor, graus"}, home_control, group="casa", owner_only=True)
    R("home_secure", "fecha/abre fechadura, portão/garagem ou arma/desarma alarme (pede confirmação)",
      {"device": "nome", "action": "abrir, fechar, trancar, destrancar, ativar, desativar"}, home_secure, group="casa", owner_only=True, risk="ask")
    R("home_scene", "ativa uma cena ou script da casa (ex. cinema, dormir, bom dia)", {"name": "nome da cena"}, home_scene, group="casa", owner_only=True)
    R("home_sensors", "lê sensores da casa: temperatura, umidade, energia, portas", {"query": "(opcional) o que procurar"}, home_sensors, group="casa", owner_only=True)
    R("ha_call", "avançado: chama qualquer serviço do Home Assistant", {"domain": "ex. light", "service": "ex. turn_on", "entity_id": "entidade", "data_json": "(opcional) JSON"}, ha_call, group="casa", owner_only=True, risk="ask")
    R("hue_set", "controla luzes Philips Hue direto na bridge", {"light": "nome da luz ou 'todas'", "action": "on, off, brilho, cor", "value": "valor"}, hue_set, group="casa", owner_only=True)
    R("wled_set", "controla fita de LED WLED", {"device": "nome ou IP", "action": "on, off, brilho, cor, preset", "value": "valor"}, wled, group="casa", owner_only=True)
    R("smart_plug", "liga/desliga tomada Shelly ou Tasmota pelo IP", {"ip": "IP da tomada", "action": "on, off, toggle"}, plug, group="casa", owner_only=True)
    R("webhook_call", "dispara um webhook cadastrado (IFTTT, Alexa routines, n8n, Zigbee2MQTT…)", {"name": "nome", "value": "(opcional) valor"}, webhook_call, group="casa", owner_only=True)
    R("mqtt_publish", "publica uma mensagem MQTT", {"topic": "tópico", "payload": "mensagem"}, mqtt_publish, group="casa", owner_only=True, risk="ask")
    R("wake_on_lan", "liga um computador/TV da rede pelo Wake-on-LAN", {"device": "nome cadastrado ou MAC"}, wake_on_lan, group="casa", owner_only=True)
