"""Motor de memória (SQLite local): histórico, fatos sobre o dono, resumos e pensamentos."""
from __future__ import annotations

import re
import sqlite3
import threading
import time

from ..config import DATA

DB = DATA / "flora.db"
_STOP = set("a o e de do da que um uma para com não nao em os as é eh por mais mas se eu você voce tu meu minha foi ser tem tá ta já ja".split())


class MemoryEngine:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self.db = sqlite3.connect(DB, check_same_thread=False, timeout=30)
        self.db.row_factory = sqlite3.Row
        with self._lock:
            self.db.executescript("""
            CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY, ts REAL, conv TEXT, role TEXT, who TEXT, text TEXT, summarized INTEGER DEFAULT 0);
            CREATE TABLE IF NOT EXISTS facts(k TEXT PRIMARY KEY, v TEXT, ts REAL);
            CREATE TABLE IF NOT EXISTS notes(id INTEGER PRIMARY KEY, ts REAL, kind TEXT, text TEXT);
            CREATE INDEX IF NOT EXISTS idx_msg_conv ON messages(conv, id);
            """)
            self.db.commit()

    # -------------------------------------------------------------- mensagens
    def add(self, conv: str, role: str, who: str, text: str) -> None:
        with self._lock:
            self.db.execute("INSERT INTO messages(ts,conv,role,who,text) VALUES(?,?,?,?,?)",
                            (time.time(), conv, role, who, text))
            self.db.commit()

    def recent(self, conv: str, n: int = 14) -> list[dict]:
        with self._lock:
            rows = self.db.execute("SELECT role,who,text,ts FROM messages WHERE conv=? ORDER BY id DESC LIMIT ?",
                                   (conv, n)).fetchall()
        return [dict(r) for r in reversed(rows)]

    def count_unsummarized(self, conv: str) -> int:
        with self._lock:
            return self.db.execute("SELECT COUNT(*) FROM messages WHERE conv=? AND summarized=0", (conv,)).fetchone()[0]

    def oldest_unsummarized(self, conv: str, n: int) -> list[sqlite3.Row]:
        with self._lock:
            return self.db.execute("SELECT id,who,text FROM messages WHERE conv=? AND summarized=0 ORDER BY id LIMIT ?",
                                   (conv, n)).fetchall()

    def mark_summarized(self, ids: list[int]) -> None:
        with self._lock:
            self.db.executemany("UPDATE messages SET summarized=1 WHERE id=?", [(i,) for i in ids])
            self.db.commit()

    # ------------------------------------------------------------------ fatos
    def set_fact(self, k: str, v: str) -> None:
        k, v = k.strip().lower()[:60], v.strip()[:300]
        if not k or not v:
            return
        with self._lock:
            self.db.execute("INSERT INTO facts(k,v,ts) VALUES(?,?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v, ts=excluded.ts",
                            (k, v, time.time()))
            self.db.commit()

    def facts(self) -> dict:
        with self._lock:
            return {r["k"]: r["v"] for r in self.db.execute("SELECT k,v FROM facts ORDER BY ts DESC LIMIT 60")}

    def delete_fact(self, k: str) -> None:
        with self._lock:
            self.db.execute("DELETE FROM facts WHERE k=?", (k,))
            self.db.commit()

    # ------------------------------------------------------------------ notas
    def add_note(self, kind: str, text: str) -> None:
        with self._lock:
            self.db.execute("INSERT INTO notes(ts,kind,text) VALUES(?,?,?)", (time.time(), kind, text))
            self.db.commit()

    def notes(self, kind: str, n: int = 5) -> list[str]:
        with self._lock:
            rows = self.db.execute("SELECT text FROM notes WHERE kind=? ORDER BY id DESC LIMIT ?", (kind, n)).fetchall()
        return [r["text"] for r in reversed(rows)]

    def recall(self, query: str, n: int = 4) -> list[str]:
        """Busca simples por palavras-chave em resumos e mensagens antigas."""
        words = [w for w in re.findall(r"\w{4,}", query.lower()) if w not in _STOP][:6]
        if not words:
            return []
        scores: dict[str, int] = {}
        with self._lock:
            for kind_sql, sql in (("note", "SELECT text FROM notes WHERE kind IN ('summary','episode')"),
                                  ("msg", "SELECT who||': '||text AS text FROM messages WHERE summarized=1 ORDER BY id DESC LIMIT 800")):
                for r in self.db.execute(sql):
                    low = r["text"].lower()
                    s = sum(1 for w in words if w in low)
                    if s:
                        scores[r["text"][:400]] = s
        return [t for t, _ in sorted(scores.items(), key=lambda x: -x[1])[:n]]

    def stats(self) -> dict:
        with self._lock:
            return {
                "messages": self.db.execute("SELECT COUNT(*) FROM messages").fetchone()[0],
                "facts": self.db.execute("SELECT COUNT(*) FROM facts").fetchone()[0],
                "summaries": self.db.execute("SELECT COUNT(*) FROM notes WHERE kind='summary'").fetchone()[0],
                "thoughts": self.db.execute("SELECT COUNT(*) FROM notes WHERE kind='thought'").fetchone()[0],
            }

    def wipe(self) -> None:
        with self._lock:
            self.db.executescript("DELETE FROM messages; DELETE FROM facts; DELETE FROM notes;")
            self.db.commit()
