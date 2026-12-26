# -*- coding: utf-8 -*-
"""SQLite-хранилище: подписчики, настройки рассылок, статистика."""
import os
import sqlite3
import threading
import time

from .config import DB_PATH

_lock = threading.Lock()


def _conn():
    os.makedirs(os.path.dirname(os.path.abspath(DB_PATH)), exist_ok=True)
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    return c


def init_db():
    with _lock, _conn() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY,
            username TEXT DEFAULT '',
            first_name TEXT DEFAULT '',
            subscribed INTEGER DEFAULT 1,
            joined REAL,
            last_seen REAL,
            streak INTEGER DEFAULT 0,
            last_checkin TEXT DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS posts_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created REAL,
            kind TEXT,
            recipients INTEGER DEFAULT 0,
            seed INTEGER
        );
        """)


def add_user(uid: int, username: str, first_name: str):
    now = time.time()
    with _lock, _conn() as c:
        c.execute("INSERT INTO users (id, username, first_name, joined, last_seen) VALUES (?,?,?,?,?) "
                  "ON CONFLICT(id) DO UPDATE SET username=excluded.username, "
                  "first_name=excluded.first_name, last_seen=excluded.last_seen, subscribed=1",
                  (uid, username or "", first_name or "", now, now))


def unsubscribe(uid: int):
    with _lock, _conn() as c:
        c.execute("UPDATE users SET subscribed=0 WHERE id=?", (uid,))


def is_subscribed(uid: int) -> bool:
    with _lock, _conn() as c:
        r = c.execute("SELECT subscribed FROM users WHERE id=?", (uid,)).fetchone()
        return bool(r and r["subscribed"])


def subscribers():
    with _lock, _conn() as c:
        return [r["id"] for r in c.execute("SELECT id FROM users WHERE subscribed=1")]


def user_count(subscribed_only=True):
    with _lock, _conn() as c:
        q = "SELECT COUNT(*) n FROM users" + (" WHERE subscribed=1" if subscribed_only else "")
        return c.execute(q).fetchone()["n"]


def check_in(uid: int, today: str) -> int:
    """Возвращает новый streak."""
    with _lock, _conn() as c:
        r = c.execute("SELECT streak, last_checkin FROM users WHERE id=?", (uid,)).fetchone()
        streak = (r["streak"] if r else 0) or 0
        last = (r["last_checkin"] if r else "") or ""
        if last == today:
            return streak
        from datetime import date, timedelta
        if last == (date.today() - timedelta(days=1)).isoformat():
            streak += 1
        else:
            streak = 1
        c.execute("UPDATE users SET streak=?, last_checkin=? WHERE id=?", (streak, today, uid))
        return streak


def log_post(kind: str, recipients: int, seed: int):
    with _lock, _conn() as c:
        c.execute("INSERT INTO posts_log (created, kind, recipients, seed) VALUES (?,?,?,?)",
                  (time.time(), kind, recipients, seed))


def posts_today() -> int:
    day_start = time.time() - (time.time() % 86400)
    with _lock, _conn() as c:
        return c.execute("SELECT COUNT(*) n FROM posts_log WHERE created>=?", (day_start,)).fetchone()["n"]
