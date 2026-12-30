"""Google (Gmail + Agenda + Tarefas) via OAuth oficial. 100% grátis, usa o seu próprio projeto no Google Cloud.

Fluxo: enviar o credentials.json (tipo 'App para computador') pela página Google da interface ->
'Conectar' (abre o navegador) -> 'Testar'. Todos os erros viram mensagens em português com o que fazer.
"""
from __future__ import annotations

import base64
import datetime as dt
import json
import re
from email.mime.text import MIMEText

from ..config import DATA, cfg

CRED = DATA / "google_credentials.json"
TOKEN = DATA / "google_token.json"
SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.send",
    "https://www.googleapis.com/auth/calendar",
    "https://www.googleapis.com/auth/tasks",
]
CONSOLE = "https://console.cloud.google.com"


class GoogleError(RuntimeError):
    """Erro já explicado em português."""


def explain(e: Exception) -> str:
    """Traduz erros do Google para algo que dá para resolver."""
    if isinstance(e, GoogleError):
        return str(e)
    raw = str(e)
    low = raw.lower()
    api = re.search(r"([a-z]+)\.googleapis\.com", raw)
    names = {"gmail": "Gmail API", "calendar": "Google Calendar API", "calendar-json": "Google Calendar API", "tasks": "Google Tasks API"}
    if "accessnotconfigured" in low or "has not been used in project" in low or "it is disabled" in low:
        nm = names.get(api.group(1), "a API do Google") if api else "a API do Google"
        return (f"{nm} está desativada no seu projeto. Abra {CONSOLE}/apis/library, procure por {nm} e clique em ATIVAR. "
                "Depois espere 1 minuto e teste de novo.")
    if "access_denied" in low or "access blocked" in low or "not completed the google verification" in low:
        return ("O Google bloqueou o login: seu e-mail não está como 'usuário de teste'. Em "
                f"{CONSOLE}/apis/credentials/consent > Público-alvo > Usuários de teste, adicione o seu Gmail e tente de novo.")
    if "invalid_grant" in low or "token has been expired or revoked" in low:
        try:
            TOKEN.unlink()
        except OSError:
            pass
        return "A autorização do Google expirou (comum em projeto em modo 'Teste', dura 7 dias). Cliquei em desconectar: conecte de novo."
    if "invalid_client" in low or "unauthorized_client" in low:
        return "O credentials.json não é válido para este tipo de app. Crie a credencial como 'App para computador' (Desktop app) e envie de novo."
    if "insufficient" in low and "scope" in low:
        try:
            TOKEN.unlink()
        except OSError:
            pass
        return "Faltam permissões (escopos) na autorização. Cliquei em desconectar: conecte de novo e marque todas as caixas."
    if "ratelimit" in low or "quota" in low or "429" in low:
        return "O Google limitou as requisições por enquanto. Tente de novo em alguns minutos."
    if "timeout" in low or "timed out" in low:
        return "O login do Google demorou demais e foi cancelado. Clique em Conectar e conclua a autorização no navegador."
    if isinstance(e, (ConnectionError, OSError)) and "winerror" in low or "connection" in low or "name resolution" in low:
        return "Sem conexão com o Google. Confira sua internet."
    if "no module named" in low:
        return "Faltam bibliotecas do Google. Rode o instalador e marque 'Google', ou: pip install google-api-python-client google-auth-oauthlib"
    return raw[:300]


# ----------------------------------------------------------------- credenciais
def save_credentials(raw: bytes | str) -> dict:
    """Valida e salva o credentials.json enviado pela interface."""
    try:
        data = json.loads(raw if isinstance(raw, str) else raw.decode("utf-8-sig"))
    except ValueError:
        raise GoogleError("Esse arquivo não é um JSON válido. Baixe o credentials.json de novo no Google Cloud.")
    kind = "installed" if "installed" in data else "web" if "web" in data else ""
    if not kind:
        raise GoogleError("JSON sem 'installed'. Crie a credencial do tipo 'App para computador' (Desktop app).")
    if kind == "web":
        raise GoogleError("Essa credencial é do tipo 'Aplicativo da Web'. Crie outra do tipo 'App para computador' (Desktop app).")
    inst = data["installed"]
    if not inst.get("client_id") or not inst.get("client_secret"):
        raise GoogleError("credentials.json incompleto (sem client_id/client_secret).")
    CRED.write_text(json.dumps(data, indent=2), encoding="utf-8")
    try:
        TOKEN.unlink()        # credencial nova = autorizar de novo
    except OSError:
        pass
    return {"project": inst.get("project_id", ""), "client_id": inst["client_id"][:18] + "…"}


def login() -> str:
    """Abre o navegador para autorizar. Chamado pelo botão 'Conectar Google'."""
    try:
        from google_auth_oauthlib.flow import InstalledAppFlow
    except Exception as e:  # noqa: BLE001
        raise GoogleError(explain(e))
    if not CRED.exists():
        raise GoogleError("Envie primeiro o arquivo credentials.json (passo 2 da página Google).")
    try:
        flow = InstalledAppFlow.from_client_secrets_file(str(CRED), SCOPES)
        try:
            creds = flow.run_local_server(port=0, prompt="consent", timeout_seconds=240,
                                          authorization_prompt_message="",
                                          success_message="Flora conectada ao Google. Pode fechar esta aba.")
        except TypeError:       # bibliotecas antigas sem timeout_seconds
            creds = flow.run_local_server(port=0, prompt="consent")
    except GoogleError:
        raise
    except Exception as e:  # noqa: BLE001
        raise GoogleError(explain(e))
    TOKEN.write_text(creds.to_json(), encoding="utf-8")
    return "Google conectado."


def logout() -> str:
    try:
        TOKEN.unlink()
    except OSError:
        pass
    return "Google desconectado."


def _creds():
    try:
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
    except Exception as e:  # noqa: BLE001
        raise GoogleError(explain(e))
    if not TOKEN.exists():
        raise GoogleError("Google não conectado. Abra a página Google e clique em Conectar.")
    c = Credentials.from_authorized_user_file(str(TOKEN))        # usa os escopos gravados no token
    if c.expired and c.refresh_token:
        try:
            c.refresh(Request())
        except Exception as e:  # noqa: BLE001
            raise GoogleError(explain(e))
        TOKEN.write_text(c.to_json(), encoding="utf-8")
    return c


def status() -> dict:
    granted = []
    if TOKEN.exists():
        try:
            granted = json.loads(TOKEN.read_text(encoding="utf-8")).get("scopes", [])
        except ValueError:
            pass
    missing = [s.rsplit("/", 1)[-1] for s in SCOPES if granted and s not in granted]
    return {"credentials_file": CRED.exists(), "connected": TOKEN.exists(), "missing_scopes": missing,
            "console": CONSOLE}


def _svc(name: str, ver: str):
    from googleapiclient.discovery import build
    return build(name, ver, credentials=_creds(), cache_discovery=False)


def _safe(fn):
    """Decorator: qualquer erro vira texto explicativo (as ferramentas nunca explodem)."""
    import functools

    @functools.wraps(fn)
    def wrapper(*a, **kw):
        try:
            return fn(*a, **kw)
        except Exception as e:  # noqa: BLE001
            return "Erro Google: " + explain(e)
    return wrapper


def test() -> dict:
    """Testa cada serviço separadamente e diz o que falta."""
    out = {}
    for name, ver, call in (
        ("gmail", "v1", lambda s: s.users().getProfile(userId="me").execute().get("emailAddress", "ok")),
        ("calendar", "v3", lambda s: s.calendarList().list(maxResults=1).execute() and "ok"),
        ("tasks", "v1", lambda s: s.tasklists().list(maxResults=1).execute() and "ok"),
    ):
        try:
            out[name] = {"ok": True, "info": call(_svc(name, ver))}
        except Exception as e:  # noqa: BLE001
            out[name] = {"ok": False, "error": explain(e)}
    return out


# ---------------------------------------------------------------------- Gmail
def _tz():
    return dt.datetime.now().astimezone().tzinfo


@_safe
def gmail_list(query: str = "is:unread", max_results: int = 5) -> str:
    g = _svc("gmail", "v1")
    msgs = g.users().messages().list(userId="me", q=query, maxResults=int(max_results)).execute().get("messages", [])
    if not msgs:
        return "Nenhum e-mail encontrado."
    out = []
    for m in msgs:
        d = g.users().messages().get(userId="me", id=m["id"], format="metadata",
                                     metadataHeaders=["From", "Subject", "Date"]).execute()
        h = {x["name"]: x["value"] for x in d["payload"]["headers"]}
        out.append(f"[{m['id']}] {h.get('From', '?')[:50]} | {h.get('Subject', '(sem assunto)')[:80]} | {d.get('snippet', '')[:100]}")
    return "\n".join(out)


@_safe
def gmail_read(id: str) -> str:  # noqa: A002
    g = _svc("gmail", "v1")
    d = g.users().messages().get(userId="me", id=id, format="full").execute()

    def walk(p):
        if p.get("mimeType") == "text/plain" and p.get("body", {}).get("data"):
            return base64.urlsafe_b64decode(p["body"]["data"]).decode("utf-8", "replace")
        for s in p.get("parts", []) or []:
            r = walk(s)
            if r:
                return r
        return ""
    return (walk(d["payload"]) or d.get("snippet", ""))[:3500]


@_safe
def gmail_send(to: str, subject: str, body: str) -> str:
    g = _svc("gmail", "v1")
    msg = MIMEText(body, _charset="utf-8")
    msg["to"], msg["subject"] = to, subject
    g.users().messages().send(userId="me", body={"raw": base64.urlsafe_b64encode(msg.as_bytes()).decode()}).execute()
    return f"E-mail enviado para {to}."


@_safe
def gmail_unread_count() -> str:
    g = _svc("gmail", "v1")
    n = g.users().labels().get(userId="me", id="INBOX").execute().get("messagesUnread", 0)
    return f"Você tem {n} e-mail(s) não lido(s) na caixa de entrada."


# --------------------------------------------------------------------- Agenda
@_safe
def calendar_list(days: int = 3) -> str:
    c = _svc("calendar", "v3")
    now = dt.datetime.now(dt.timezone.utc)
    ev = c.events().list(calendarId="primary", timeMin=now.isoformat(), timeMax=(now + dt.timedelta(days=int(days))).isoformat(),
                         singleEvents=True, orderBy="startTime", maxResults=15).execute().get("items", [])
    if not ev:
        return f"Nada na agenda nos próximos {days} dias."
    lines = []
    for e in ev:
        raw = e["start"].get("dateTime") or e["start"].get("date")
        try:
            t = dt.datetime.fromisoformat(raw.replace("Z", "+00:00"))
            when = t.astimezone(_tz()).strftime("%d/%m %H:%M") if "T" in raw else t.strftime("%d/%m (dia todo)")
        except ValueError:
            when = raw[:16]
        lines.append(f"{when} — {e.get('summary', '(sem título)')}")
    return "\n".join(lines)


@_safe
def calendar_create(title: str, start: str, end: str = "", description: str = "") -> str:
    """start/end em ISO local, ex. 2026-12-25T15:00:00"""
    c = _svc("calendar", "v3")
    s = dt.datetime.fromisoformat(start)
    e = dt.datetime.fromisoformat(end) if end else s + dt.timedelta(hours=1)
    tz = cfg.get("timezone") or "America/Bahia"
    c.events().insert(calendarId="primary", body={
        "summary": title, "description": description,
        "start": {"dateTime": s.isoformat(), "timeZone": tz}, "end": {"dateTime": e.isoformat(), "timeZone": tz}}).execute()
    return f"Evento '{title}' criado para {s:%d/%m %H:%M}."


# --------------------------------------------------------------------- Tarefas
@_safe
def tasks_list() -> str:
    t = _svc("tasks", "v1")
    items = t.tasks().list(tasklist="@default", showCompleted=False, maxResults=20).execute().get("items", [])
    if not items:
        return "Nenhuma tarefa pendente."
    return "\n".join(f"[{i['id']}] {i.get('title', '')}" for i in items)


@_safe
def tasks_add(title: str) -> str:
    _svc("tasks", "v1").tasks().insert(tasklist="@default", body={"title": title}).execute()
    return f"Tarefa '{title}' adicionada."


@_safe
def tasks_done(id: str) -> str:  # noqa: A002
    _svc("tasks", "v1").tasks().patch(tasklist="@default", task=id, body={"status": "completed"}).execute()
    return "Tarefa concluída."


def register(reg) -> None:
    g = "google"
    reg.register("gmail_list", "lista e-mails (query no formato do Gmail, ex. is:unread)", {"query": "busca", "max_results": "quantidade"}, group=g, owner_only=True)(gmail_list)
    reg.register("gmail_read", "lê o corpo de um e-mail pelo id", {"id": "id do e-mail"}, group=g, owner_only=True)(gmail_read)
    reg.register("gmail_unread_count", "conta e-mails não lidos", {}, group=g, owner_only=True)(gmail_unread_count)
    reg.register("gmail_send", "envia um e-mail", {"to": "destinatário", "subject": "assunto", "body": "texto"}, group=g, owner_only=True, risk="ask")(gmail_send)
    reg.register("calendar_list", "mostra os próximos compromissos da agenda", {"days": "quantos dias à frente"}, group=g, owner_only=True)(calendar_list)
    reg.register("calendar_create", "cria um evento na agenda", {"title": "título", "start": "ISO ex. 2026-12-25T15:00:00", "end": "(opcional) ISO", "description": "(opcional)"}, group=g, owner_only=True, risk="ask")(calendar_create)
    reg.register("tasks_list", "lista tarefas pendentes do Google Tarefas", {}, group=g, owner_only=True)(tasks_list)
    reg.register("tasks_add", "adiciona uma tarefa ao Google Tarefas", {"title": "texto da tarefa"}, group=g, owner_only=True)(tasks_add)
    reg.register("tasks_done", "marca tarefa como concluída", {"id": "id da tarefa"}, group=g, owner_only=True)(tasks_done)
