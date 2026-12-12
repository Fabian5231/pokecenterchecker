"""SQLite-Speicher: aktueller Produkt-Snapshot, Ereignisse und Pruef-Historie."""
import json
import sqlite3
import zlib
import threading
from datetime import datetime, timezone, timedelta

import config
from config import DB_PATH

_lock = threading.Lock()


def _conn():
    c = sqlite3.connect(DB_PATH, timeout=30)
    c.row_factory = sqlite3.Row
    return c


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def init():
    with _lock, _conn() as c:
        c.executescript(
            """
            CREATE TABLE IF NOT EXISTS products (
                id          TEXT PRIMARY KEY,
                name        TEXT,
                url         TEXT,
                price       TEXT,
                available   INTEGER,
                first_seen  TEXT,
                last_seen   TEXT
            );
            CREATE TABLE IF NOT EXISTS events (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                ts          TEXT,
                type        TEXT,      -- 'new' | 'restock'
                product_id  TEXT,
                name        TEXT,
                url         TEXT,
                price       TEXT
            );
            CREATE TABLE IF NOT EXISTS checks (
                id            INTEGER PRIMARY KEY AUTOINCREMENT,
                ts            TEXT,
                status        TEXT,    -- 'ok' | 'queue' | 'maintenance' | 'blocked' | 'empty' | 'error'
                num_products  INTEGER,
                num_available INTEGER,
                note          TEXT
            );
            CREATE INDEX IF NOT EXISTS checks_ts ON checks(ts);
            CREATE TABLE IF NOT EXISTS checks_archive (
                first_id INTEGER PRIMARY KEY, last_id INTEGER, n INTEGER, data BLOB
            );
            CREATE TABLE IF NOT EXISTS settings (
                key    TEXT PRIMARY KEY,
                value  TEXT
            );
            """
        )


# --- Einstellungen (zur Laufzeit ueber die Weboberflaeche aenderbar) --------
def get_setting(key: str, default: str | None = None) -> str | None:
    with _lock, _conn() as c:
        row = c.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return row["value"] if row else default


def set_setting(key: str, value: str):
    with _lock, _conn() as c:
        c.execute(
            """INSERT INTO settings (key, value) VALUES (?,?)
               ON CONFLICT(key) DO UPDATE SET value=excluded.value""",
            (key, str(value)),
        )


def clamp_interval(seconds: int) -> int:
    return max(config.INTERVAL_MIN_SECONDS,
               min(int(seconds), config.INTERVAL_MAX_SECONDS))


def check_interval() -> int:
    """Aktuelles Pruefintervall: Wert aus der Weboberflaeche, sonst aus .env."""
    val = get_setting("check_interval")
    if val is None:
        return config.CHECK_INTERVAL_SECONDS
    try:
        return clamp_interval(int(val))
    except (TypeError, ValueError):
        return config.CHECK_INTERVAL_SECONDS


def set_check_interval(seconds: int) -> int:
    seconds = clamp_interval(seconds)
    set_setting("check_interval", seconds)
    return seconds


def paused() -> bool:
    """Ist die Ueberwachung ueber die Weboberflaeche pausiert?

    Pausiert heisst: keine Pruefungen und keine Telegram-Nachrichten. Der
    Wert liegt in der DB, damit die Pause auch einen Neustart uebersteht.
    """
    return get_setting("paused") == "1"


def set_paused(value: bool) -> bool:
    value = bool(value)
    set_setting("paused", "1" if value else "0")
    return value


def telegram_on() -> bool:
    """Darf der Telegram-Bot Nachrichten schicken?

    Unabhaengig von der Pause: der Monitor prueft ganz normal weiter und
    erfasst auch Ereignisse - nur verschickt wird nichts. Ohne gesetzten
    Wert ist der Bot an (Standard wie bisher).
    """
    return get_setting("telegram_on", "1") != "0"


def set_telegram_on(value: bool) -> bool:
    value = bool(value)
    set_setting("telegram_on", "1" if value else "0")
    return value


def get_known_products() -> dict:
    with _lock, _conn() as c:
        rows = c.execute("SELECT * FROM products").fetchall()
    return {r["id"]: dict(r) for r in rows}


def upsert_products(products: list, seen_ts: str):
    """Snapshot der aktuell sichtbaren Produkte speichern/aktualisieren."""
    with _lock, _conn() as c:
        for p in products:
            existing = c.execute(
                "SELECT first_seen FROM products WHERE id=?", (p["id"],)
            ).fetchone()
            first_seen = existing["first_seen"] if existing else seen_ts
            c.execute(
                """INSERT INTO products (id, name, url, price, available, first_seen, last_seen)
                   VALUES (?,?,?,?,?,?,?)
                   ON CONFLICT(id) DO UPDATE SET
                       name=excluded.name, url=excluded.url, price=excluded.price,
                       available=excluded.available, last_seen=excluded.last_seen""",
                (p["id"], p["name"], p["url"], p["price"],
                 1 if p["available"] else 0, first_seen, seen_ts),
            )


def add_event(ev_type: str, p: dict, ts: str):
    with _lock, _conn() as c:
        c.execute(
            "INSERT INTO events (ts, type, product_id, name, url, price) VALUES (?,?,?,?,?,?)",
            (ts, ev_type, p["id"], p["name"], p["url"], p.get("price")),
        )


def _archive_checks(c):
    # One compressed batch per pass. Keep the original column names and IDs.
    cutoff = (datetime.now(timezone.utc) - timedelta(days=90)).isoformat(timespec="seconds")
    rows = c.execute("SELECT * FROM checks WHERE ts < ? ORDER BY ts, id LIMIT 1000",
                     (cutoff,)).fetchall()
    if not rows:
        return
    ids = [row["id"] for row in rows]
    data = zlib.compress(json.dumps([dict(row) for row in rows], ensure_ascii=False).encode())
    c.execute("INSERT INTO checks_archive VALUES (?,?,?,?)", (min(ids), max(ids), len(ids), data))
    c.executemany("DELETE FROM checks WHERE id=?", [(i,) for i in ids])


def add_check(status: str, num_products: int, num_available: int, note: str = ""):
    with _lock, _conn() as c:
        check = c.execute(
            "INSERT INTO checks (ts, status, num_products, num_available, note) VALUES (?,?,?,?,?)",
            (now_iso(), status, num_products, num_available, note),
        )
        if check.lastrowid % 100 == 0:
            _archive_checks(c)


def recent_events(limit: int = 50) -> list:
    with _lock, _conn() as c:
        rows = c.execute(
            "SELECT * FROM events ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
    return [dict(r) for r in rows]


def recent_checks(limit: int = 30, offset: int = 0) -> list:
    with _lock, _conn() as c:
        rows = c.execute(
            "SELECT * FROM checks ORDER BY id DESC LIMIT ? OFFSET ?",
            (limit, offset),
        ).fetchall()
    return [dict(r) for r in rows]


def count_checks() -> int:
    with _lock, _conn() as c:
        row = c.execute("SELECT COUNT(*) AS n FROM checks").fetchone()
    return row["n"]


def current_products() -> list:
    with _lock, _conn() as c:
        rows = c.execute(
            "SELECT * FROM products ORDER BY available DESC, name ASC"
        ).fetchall()
    return [dict(r) for r in rows]


def last_check() -> dict | None:
    with _lock, _conn() as c:
        row = c.execute("SELECT * FROM checks ORDER BY id DESC LIMIT 1").fetchone()
    return dict(row) if row else None


def has_baseline() -> bool:
    """Wurde schon mindestens einmal erfolgreich geprueft?"""
    with _lock, _conn() as c:
        row = c.execute("SELECT COUNT(*) AS n FROM checks WHERE status='ok'").fetchone()
    return row["n"] > 0
