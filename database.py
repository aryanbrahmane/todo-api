"""
SQLite storage layer for the Task Management API (Week 3 Assignment A2).
"""

import os
import sqlite3
from pathlib import Path
from typing import Dict, List

DEFAULT_DB_PATH = Path(__file__).resolve().parent / "tasks.db"

INITIAL_TASKS: List[Dict[str, object]] = [
    {"title": "Buy groceries", "done": False},
    {"title": "Complete Backend Assignment", "done": True},
    {"title": "Review pull requests", "done": False},
]


def get_db_path() -> Path:
    """Returns the configured SQLite database file path."""
    env_path = os.getenv("TASKS_DB_PATH")
    return Path(env_path) if env_path else DEFAULT_DB_PATH


def get_connection() -> sqlite3.Connection:
    """Opens a new SQLite connection with Row factory enabled."""
    conn = sqlite3.connect(get_db_path())
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    """Creates the tasks table if missing and seeds initial tasks once."""
    with get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                done INTEGER NOT NULL DEFAULT 0
            )
            """
        )
        row = conn.execute("SELECT COUNT(*) AS cnt FROM tasks").fetchone()
        if row["cnt"] == 0:
            # Wrap initial seeding in a transaction so all 3 tasks succeed or roll back together.
            conn.executemany(
                "INSERT INTO tasks (title, done) VALUES (?, ?)",
                [(t["title"], int(bool(t["done"]))) for t in INITIAL_TASKS],
            )
