"""SQLite persistence: fighters, matches, and per-arena Elo ratings.

Minimal on purpose - this is the Phase-1 skeleton. Schemas are created on first
run; migrations are a Phase-2 concern (see ROADMAP.md).
"""
from __future__ import annotations

import json
import os
import sqlite3
import time

DB_PATH = os.environ.get("ARENA_DB", os.path.join(os.path.dirname(__file__), "arena.db"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS matches (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    arena_id TEXT NOT NULL,
    seed INTEGER NOT NULL,
    winner TEXT,
    reason TEXT,
    payload TEXT NOT NULL,      -- full result JSON (rulesets, scores, errors)
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS ratings (
    key TEXT NOT NULL,          -- "<arena_id>|<fighter_key>" or "overall|<fighter_key>"
    elo REAL NOT NULL DEFAULT 1000,
    wins INTEGER NOT NULL DEFAULT 0,
    losses INTEGER NOT NULL DEFAULT 0,
    draws INTEGER NOT NULL DEFAULT 0,
    updated_at REAL NOT NULL,
    PRIMARY KEY (key)
);
"""


def _conn():
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    return c


def init() -> None:
    with _conn() as c:
        c.executescript(SCHEMA)


def save_match(arena_id: str, seed: int, winner, reason: str, payload: dict) -> int:
    with _conn() as c:
        cur = c.execute(
            "INSERT INTO matches(arena_id, seed, winner, reason, payload, created_at)"
            " VALUES (?,?,?,?,?,?)",
            (arena_id, seed, str(winner), reason, json.dumps(payload), time.time()),
        )
        return cur.lastrowid


def get_rating(key: str) -> dict:
    with _conn() as c:
        row = c.execute("SELECT * FROM ratings WHERE key=?", (key,)).fetchone()
        if row:
            return dict(row)
        return {"key": key, "elo": 1000.0, "wins": 0, "losses": 0, "draws": 0}


def set_rating(key: str, elo: float, wins: int, losses: int, draws: int) -> None:
    with _conn() as c:
        c.execute(
            "INSERT INTO ratings(key, elo, wins, losses, draws, updated_at)"
            " VALUES (?,?,?,?,?,?)"
            " ON CONFLICT(key) DO UPDATE SET elo=?, wins=?, losses=?, draws=?, updated_at=?",
            (key, elo, wins, losses, draws, time.time(),
             elo, wins, losses, draws, time.time()),
        )


def leaderboard(arena_id: str | None = None, limit: int = 50) -> list[dict]:
    prefix = f"{arena_id}|" if arena_id else "overall|"
    with _conn() as c:
        rows = c.execute(
            "SELECT * FROM ratings WHERE key LIKE ? ORDER BY elo DESC LIMIT ?",
            (prefix + "%", limit),
        ).fetchall()
        return [{**dict(r), "fighter": r["key"].split("|", 1)[1]} for r in rows]
