"""
PostgreSQL storage layer for the Task Management API (Week 1 / A3).
"""

from contextlib import contextmanager
from datetime import datetime, timezone
import os
import time
from typing import Dict, Iterator, List, Optional

from dotenv import load_dotenv
import psycopg
from psycopg.rows import dict_row

load_dotenv()

INITIAL_TASKS: List[Dict[str, object]] = [
    {"title": "Buy groceries", "done": False},
    {"title": "Complete Backend Assignment", "done": True},
    {"title": "Review pull requests", "done": False},
]

TASK_COLUMNS = "id, title, done, created_at, updated_at"


def get_database_url() -> str:
    """Returns the PostgreSQL connection string from the environment."""
    raw_url = os.getenv("DATABASE_URL")
    if not raw_url:
        raise RuntimeError(
            "DATABASE_URL is not set. Copy .env.example to .env or set DATABASE_URL."
        )
    if raw_url.startswith("postgres://"):
        return "postgresql://" + raw_url[len("postgres://") :]
    return raw_url


@contextmanager
def get_connection() -> Iterator[psycopg.Connection]:
    """Opens a PostgreSQL connection, manages its transaction, and always closes it."""
    conn = psycopg.connect(get_database_url(), row_factory=dict_row)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _format_ts(value: object) -> Optional[str]:
    """Formats a datetime or timestamp value as a UTC ISO-8601 string."""
    if isinstance(value, datetime):
        return value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return str(value) if value is not None else None


def _row_to_task(row: Dict[str, object]) -> Dict[str, object]:
    """Converts a PostgreSQL row dictionary into an API-compatible task dictionary."""
    return {
        "id": row["id"],
        "title": row["title"],
        "done": bool(row["done"]),
        "created_at": _format_ts(row.get("created_at")),
        "updated_at": _format_ts(row.get("updated_at")),
    }


def init_db(max_attempts: int = 10, retry_delay: float = 1.5) -> None:
    """Creates/updates the tasks table, adds indexes, and seeds initial tasks once."""
    last_error: Optional[Exception] = None
    for attempt in range(1, max_attempts + 1):
        try:
            with get_connection() as conn:
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS tasks (
                        id SERIAL PRIMARY KEY,
                        title TEXT NOT NULL,
                        done BOOLEAN NOT NULL DEFAULT FALSE,
                        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                        updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                    )
                    """
                )
                conn.execute(
                    "ALTER TABLE tasks ADD COLUMN IF NOT EXISTS created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()"
                )
                conn.execute(
                    "ALTER TABLE tasks ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()"
                )
                conn.execute("CREATE INDEX IF NOT EXISTS idx_tasks_done ON tasks(done)")
                conn.execute("CREATE INDEX IF NOT EXISTS idx_tasks_title ON tasks(title)")

                row = conn.execute("SELECT COUNT(*) AS cnt FROM tasks").fetchone()
                if row["cnt"] == 0:
                    with conn.cursor() as cur:
                        cur.executemany(
                            "INSERT INTO tasks (title, done) VALUES (%s, %s)",
                            [(t["title"], bool(t["done"])) for t in INITIAL_TASKS],
                        )
            return
        except psycopg.OperationalError as exc:
            last_error = exc
            if attempt == max_attempts:
                break
            time.sleep(retry_delay)

    raise RuntimeError(f"Could not connect to PostgreSQL after {max_attempts} attempts: {last_error}")


def _escape_like(term: str) -> str:
    """Escapes SQL LIKE wildcard characters so user input is matched literally."""
    return term.replace("!", "!!").replace("%", "!%").replace("_", "!_")


def list_tasks(
    done: Optional[bool] = None,
    search: Optional[str] = None,
    sort: Optional[str] = None,
) -> List[Dict[str, object]]:
    """Fetches tasks from PostgreSQL with optional status filter, title search, and sorting."""
    query = f"SELECT {TASK_COLUMNS} FROM tasks"
    clauses: List[str] = []
    params: List[object] = []

    if done is not None:
        clauses.append("done = %s")
        params.append(bool(done))

    if search:
        clauses.append("title ILIKE %s ESCAPE '!'")
        params.append(f"%{_escape_like(search)}%")

    if clauses:
        query += " WHERE " + " AND ".join(clauses)

    if sort == "title":
        query += " ORDER BY LOWER(title) ASC, id ASC"
    else:
        query += " ORDER BY id ASC"

    with get_connection() as conn:
        rows = conn.execute(query, params).fetchall()
    return [_row_to_task(row) for row in rows]


def get_task_by_id(task_id: int) -> Optional[Dict[str, object]]:
    """Fetches a single task by primary key using a parameterized query."""
    with get_connection() as conn:
        row = conn.execute(
            f"SELECT {TASK_COLUMNS} FROM tasks WHERE id = %s",
            (task_id,),
        ).fetchone()
    return _row_to_task(row) if row else None


def create_task(title: str) -> Dict[str, object]:
    """Inserts a new task into PostgreSQL and returns the created record."""
    with get_connection() as conn:
        row = conn.execute(
            f"INSERT INTO tasks (title, done) VALUES (%s, %s) RETURNING {TASK_COLUMNS}",
            (title, False),
        ).fetchone()
    return _row_to_task(row)


def update_task(
    task_id: int,
    title: Optional[str] = None,
    done: Optional[bool] = None,
) -> Optional[Dict[str, object]]:
    """Updates an existing task in PostgreSQL and returns it, or None if not found."""
    with get_connection() as conn:
        row = conn.execute(
            f"""
            UPDATE tasks
            SET title = COALESCE(%s, title),
                done = COALESCE(%s, done),
                updated_at = NOW()
            WHERE id = %s
            RETURNING {TASK_COLUMNS}
            """,
            (title, done, task_id),
        ).fetchone()
    return _row_to_task(row) if row else None


def delete_task(task_id: int) -> bool:
    """Deletes a task by ID; returns True if a row was deleted."""
    with get_connection() as conn:
        cursor = conn.execute("DELETE FROM tasks WHERE id = %s", (task_id,))
    return cursor.rowcount > 0


def get_stats() -> Dict[str, int]:
    """Computes total, completed, and open task counts in PostgreSQL."""
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT COUNT(*) AS total,
                   COUNT(*) FILTER (WHERE done) AS completed
            FROM tasks
            """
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
    with get_connection() as conn:
        conn.execute("TRUNCATE TABLE tasks RESTART IDENTITY")
        with conn.cursor() as cur:
            cur.executemany(
                "INSERT INTO tasks (title, done) VALUES (%s, %s)",
                [(t["title"], bool(t["done"])) for t in INITIAL_TASKS],
            )
    return len(INITIAL_TASKS)


def check_db_health() -> bool:
    """Runs SELECT 1 against PostgreSQL to verify database connectivity."""
    with get_connection() as conn:
        row = conn.execute("SELECT 1 AS ok").fetchone()
    return bool(row and row["ok"] == 1)
