"""
SQLite storage layer for the Task Management API (Week 3 Assignment A2).
"""

from contextlib import contextmanager
from datetime import datetime, timezone
import os
import sqlite3
from pathlib import Path
from typing import Dict, Iterator, List, Optional

DEFAULT_DB_PATH = Path(__file__).resolve().parent / "tasks.db"

INITIAL_TASKS: List[Dict[str, object]] = [
    {"title": "Buy groceries", "done": False},
    {"title": "Complete Backend Assignment", "done": True},
    {"title": "Review pull requests", "done": False},
]

TASK_COLUMNS = "id, title, done, created_at, updated_at"


def _utc_now() -> str:
    """Returns the current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def get_db_path() -> Path:
    """Returns the configured SQLite database file path."""
    env_path = os.getenv("TASKS_DB_PATH")
    return Path(env_path) if env_path else DEFAULT_DB_PATH


@contextmanager
def get_connection() -> Iterator[sqlite3.Connection]:
    """Opens a SQLite connection, manages its transaction, and always closes it."""
    conn = sqlite3.connect(get_db_path())
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _row_to_task(row: sqlite3.Row) -> Dict[str, object]:
    """Converts a SQLite Row into an API-compatible task dictionary."""
    return {
        "id": row["id"],
        "title": row["title"],
        "done": bool(row["done"]),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def _escape_like(term: str) -> str:
    """Escapes SQL LIKE wildcard characters so user input is matched literally."""
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def init_db() -> None:
    """Creates/updates the tasks table, adds indexes, and seeds initial tasks once."""
    with get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                done INTEGER NOT NULL DEFAULT 0,
                created_at TEXT,
                updated_at TEXT
            )
            """
        )

        existing_cols = {
            row["name"]
            for row in conn.execute("PRAGMA table_info(tasks)").fetchall()
        }
        now = _utc_now()
        if "created_at" not in existing_cols:
            conn.execute("ALTER TABLE tasks ADD COLUMN created_at TEXT")
            conn.execute(
                "UPDATE tasks SET created_at = ? WHERE created_at IS NULL",
                (now,),
            )
        if "updated_at" not in existing_cols:
            conn.execute("ALTER TABLE tasks ADD COLUMN updated_at TEXT")
            conn.execute(
                "UPDATE tasks SET updated_at = ? WHERE updated_at IS NULL",
                (now,),
            )

        # Indexes speed up filtering by completion status and searching/sorting by title.
        conn.execute("CREATE INDEX IF NOT EXISTS idx_tasks_done ON tasks(done)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_tasks_title ON tasks(title)")

        row = conn.execute("SELECT COUNT(*) AS cnt FROM tasks").fetchone()
        if row["cnt"] == 0:
            # Wrap initial seeding in a transaction so all 3 tasks succeed or roll back together.
            conn.executemany(
                "INSERT INTO tasks (title, done, created_at, updated_at) VALUES (?, ?, ?, ?)",
                [(t["title"], int(bool(t["done"])), now, now) for t in INITIAL_TASKS],
            )


def list_tasks(
    done: Optional[bool] = None,
    search: Optional[str] = None,
    sort: Optional[str] = None,
) -> List[Dict[str, object]]:
    """Fetches tasks from SQLite with optional status filter, title search, and sorting."""
    query = f"SELECT {TASK_COLUMNS} FROM tasks"
    clauses: List[str] = []
    params: List[object] = []

    if done is not None:
        clauses.append("done = ?")
        params.append(int(done))

    if search:
        clauses.append("LOWER(title) LIKE LOWER(?) ESCAPE '\\'")
        params.append(f"%{_escape_like(search)}%")

    if clauses:
        query += " WHERE " + " AND ".join(clauses)

    if sort == "title":
        query += " ORDER BY title COLLATE NOCASE ASC, id ASC"
    else:
        query += " ORDER BY id ASC"

    with get_connection() as conn:
        rows = conn.execute(query, params).fetchall()
    return [_row_to_task(row) for row in rows]


def get_task_by_id(task_id: int) -> Optional[Dict[str, object]]:
    """Fetches a single task by primary key using a parameterized query."""
    with get_connection() as conn:
        row = conn.execute(
            f"SELECT {TASK_COLUMNS} FROM tasks WHERE id = ?",
            (task_id,),
        ).fetchone()
    return _row_to_task(row) if row else None


def create_task(title: str) -> Dict[str, object]:
    """Inserts a new task into SQLite and returns the created record."""
    now = _utc_now()
    with get_connection() as conn:
        cursor = conn.execute(
            "INSERT INTO tasks (title, done, created_at, updated_at) VALUES (?, ?, ?, ?)",
            (title, 0, now, now),
        )
        new_id = cursor.lastrowid
        row = conn.execute(
            f"SELECT {TASK_COLUMNS} FROM tasks WHERE id = ?",
            (new_id,),
        ).fetchone()
    return _row_to_task(row)


def update_task(
    task_id: int,
    title: Optional[str] = None,
    done: Optional[bool] = None,
) -> Optional[Dict[str, object]]:
    """Updates an existing task in SQLite and returns it, or None if not found."""
    with get_connection() as conn:
        existing = conn.execute(
            f"SELECT {TASK_COLUMNS} FROM tasks WHERE id = ?",
            (task_id,),
        ).fetchone()
        if existing is None:
            return None

        new_title = title if title is not None else existing["title"]
        new_done = int(done) if done is not None else existing["done"]
        now = _utc_now()

        conn.execute(
            "UPDATE tasks SET title = ?, done = ?, updated_at = ? WHERE id = ?",
            (new_title, new_done, now, task_id),
        )
        updated = conn.execute(
            f"SELECT {TASK_COLUMNS} FROM tasks WHERE id = ?",
            (task_id,),
        ).fetchone()
    return _row_to_task(updated)


def delete_task(task_id: int) -> bool:
    """Deletes a task by ID; returns True if a row was deleted."""
    with get_connection() as conn:
        cursor = conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
    return cursor.rowcount > 0


def get_stats() -> Dict[str, int]:
    """Computes total, completed, and open task counts in SQL."""
    with get_connection() as conn:
        row = conn.execute(
            "SELECT COUNT(*) AS total, COALESCE(SUM(done), 0) AS completed FROM tasks"
        ).fetchone()
    total = int(row["total"])
    completed = int(row["completed"])
    return {
        "total": total,
        "done": completed,
        "open": total - completed,
    }


def reset_tasks() -> int:
    """Resets the tasks table to the initial 3 seeded tasks in one transaction."""
    now = _utc_now()
    with get_connection() as conn:
        conn.execute("DELETE FROM tasks")
        conn.execute("DELETE FROM sqlite_sequence WHERE name = 'tasks'")
        conn.executemany(
            "INSERT INTO tasks (title, done, created_at, updated_at) VALUES (?, ?, ?, ?)",
            [(t["title"], int(bool(t["done"])), now, now) for t in INITIAL_TASKS],
        )
    return len(INITIAL_TASKS)
