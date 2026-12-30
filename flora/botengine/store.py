"""Banco de dados do bot (SQLite): economia, XP, avisos, gacha, tags, lembretes, sorteios, loja e configuração por servidor."""
from __future__ import annotations

import json
import sqlite3
import threading
import time

from ..config import DATA

SCHEMA = """
CREATE TABLE IF NOT EXISTS eco(user INTEGER PRIMARY KEY, bal INTEGER DEFAULT 0, bank INTEGER DEFAULT 0, daily_ts REAL DEFAULT 0,
  work_ts REAL DEFAULT 0, streak INTEGER DEFAULT 0, rep INTEGER DEFAULT 0, rep_ts REAL DEFAULT 0, married INTEGER DEFAULT 0,
  bio TEXT DEFAULT '', afk TEXT DEFAULT '', birthday TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS xp(guild INTEGER, user INTEGER, xp INTEGER DEFAULT 0, lvl INTEGER DEFAULT 0, last REAL DEFAULT 0, msgs INTEGER DEFAULT 0,
  PRIMARY KEY(guild,user));
CREATE TABLE IF NOT EXISTS inv(user INTEGER, item TEXT, qty INTEGER DEFAULT 0, PRIMARY KEY(user,item));
CREATE TABLE IF NOT EXISTS chars(guild INTEGER, cid INTEGER, name TEXT, series TEXT, image TEXT, value INTEGER, owner INTEGER DEFAULT 0,
  ts REAL DEFAULT 0, PRIMARY KEY(guild,cid));
CREATE TABLE IF NOT EXISTS gstate(guild INTEGER, user INTEGER, rolls INTEGER DEFAULT 10, reset_ts REAL DEFAULT 0, claim_ts REAL DEFAULT 0,
  PRIMARY KEY(guild,user));
CREATE TABLE IF NOT EXISTS warns(id INTEGER PRIMARY KEY AUTOINCREMENT, guild INTEGER, user INTEGER, mod INTEGER, reason TEXT, ts REAL);
CREATE TABLE IF NOT EXISTS gcfg(guild INTEGER, key TEXT, value TEXT, PRIMARY KEY(guild,key));
CREATE TABLE IF NOT EXISTS tags(guild INTEGER, name TEXT, content TEXT, author INTEGER, uses INTEGER DEFAULT 0, PRIMARY KEY(guild,name));
CREATE TABLE IF NOT EXISTS reminders(id INTEGER PRIMARY KEY AUTOINCREMENT, user INTEGER, channel INTEGER, ts REAL, text TEXT);
CREATE TABLE IF NOT EXISTS giveaways(id INTEGER PRIMARY KEY AUTOINCREMENT, guild INTEGER, channel INTEGER, message INTEGER, prize TEXT,
  end_ts REAL, winners INTEGER DEFAULT 1, done INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS shop(guild INTEGER, id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, price INTEGER, role INTEGER DEFAULT 0, descr TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS stars(guild INTEGER, message INTEGER, board_msg INTEGER, PRIMARY KEY(guild,message));
"""


class Store:
    def __init__(self, path=None) -> None:
        self.path = str(path or (DATA / "bot.db"))
        self._lock = threading.RLock()
        self.db = sqlite3.connect(self.path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        with self._lock:
            self.db.executescript(SCHEMA)
            self.db.commit()

    def q(self, sql: str, args: tuple = ()):
        with self._lock:
            cur = self.db.execute(sql, args)
            self.db.commit()
            return cur

    def one(self, sql: str, args: tuple = ()):
        with self._lock:
            return self.db.execute(sql, args).fetchone()

    def all(self, sql: str, args: tuple = ()):
        with self._lock:
            return self.db.execute(sql, args).fetchall()

    # ------------------------------------------------------------- economia
    def user(self, uid: int) -> sqlite3.Row:
        self.q("INSERT OR IGNORE INTO eco(user) VALUES(?)", (uid,))
        return self.one("SELECT * FROM eco WHERE user=?", (uid,))

    def bal(self, uid: int) -> int:
        return self.user(uid)["bal"]

    def add_bal(self, uid: int, n: int) -> int:
        self.user(uid)
        self.q("UPDATE eco SET bal=MAX(0,bal+?) WHERE user=?", (int(n), uid))
        return self.bal(uid)

    def take(self, uid: int, n: int) -> bool:
        """Tira dinheiro só se tiver o suficiente (atômico)."""
        n = int(n)
        if n <= 0:
            return False
        with self._lock:
            self.user(uid)
            cur = self.db.execute("UPDATE eco SET bal=bal-? WHERE user=? AND bal>=?", (n, uid, n))
            self.db.commit()
            return cur.rowcount == 1

    def set_field(self, uid: int, field: str, value) -> None:
        assert field in {"bal", "bank", "daily_ts", "work_ts", "streak", "rep", "rep_ts", "married", "bio", "afk", "birthday"}
        self.user(uid)
        self.q(f"UPDATE eco SET {field}=? WHERE user=?", (value, uid))

    def top_bal(self, limit: int = 10):
        return self.all("SELECT user, bal+bank AS total FROM eco WHERE bal+bank>0 ORDER BY total DESC LIMIT ?", (limit,))

    # ------------------------------------------------------------------ xp
    @staticmethod
    def need(lvl: int) -> int:
        return 5 * lvl * lvl + 50 * lvl + 100     # fórmula do MEE6

    def add_xp(self, guild: int, uid: int, amount: int, cooldown: float = 0.0) -> tuple[int, bool]:
        """Devolve (novo_nível, subiu?). Respeita o cooldown por usuário."""
        self.q("INSERT OR IGNORE INTO xp(guild,user) VALUES(?,?)", (guild, uid))
        r = self.one("SELECT * FROM xp WHERE guild=? AND user=?", (guild, uid))
        now = time.time()
        if cooldown and now - r["last"] < cooldown:
            return r["lvl"], False
        xp, lvl = r["xp"] + amount, r["lvl"]
        up = False
        while xp >= self.need(lvl):
            xp -= self.need(lvl)
            lvl += 1
            up = True
        self.q("UPDATE xp SET xp=?, lvl=?, last=?, msgs=msgs+1 WHERE guild=? AND user=?", (xp, lvl, now, guild, uid))
        return lvl, up

    def xp_row(self, guild: int, uid: int):
        self.q("INSERT OR IGNORE INTO xp(guild,user) VALUES(?,?)", (guild, uid))
        return self.one("SELECT * FROM xp WHERE guild=? AND user=?", (guild, uid))

    def rank_pos(self, guild: int, uid: int) -> int:
        r = self.xp_row(guild, uid)
        return self.one("SELECT COUNT(*)+1 AS n FROM xp WHERE guild=? AND (lvl>? OR (lvl=? AND xp>?))",
                        (guild, r["lvl"], r["lvl"], r["xp"]))["n"]

    def top_xp(self, guild: int, limit: int = 10):
        return self.all("SELECT user,lvl,xp FROM xp WHERE guild=? ORDER BY lvl DESC, xp DESC LIMIT ?", (guild, limit))

    # ------------------------------------------------------------ inventário
    def inv_add(self, uid: int, item: str, n: int = 1) -> None:
        self.q("INSERT INTO inv(user,item,qty) VALUES(?,?,?) ON CONFLICT(user,item) DO UPDATE SET qty=MAX(0,qty+?)", (uid, item, max(0, n), n))

    def inv(self, uid: int):
        return self.all("SELECT item,qty FROM inv WHERE user=? AND qty>0 ORDER BY item", (uid,))

    # --------------------------------------------------------- config servidor
    def cget(self, guild: int, key: str, default=None):
        r = self.one("SELECT value FROM gcfg WHERE guild=? AND key=?", (guild, key))
        if not r:
            return default
        try:
            return json.loads(r["value"])
        except ValueError:
            return default

    def cset(self, guild: int, key: str, value) -> None:
        self.q("INSERT INTO gcfg(guild,key,value) VALUES(?,?,?) ON CONFLICT(guild,key) DO UPDATE SET value=excluded.value",
               (guild, key, json.dumps(value, ensure_ascii=False)))

    def cdel(self, guild: int, key: str) -> None:
        self.q("DELETE FROM gcfg WHERE guild=? AND key=?", (guild, key))
