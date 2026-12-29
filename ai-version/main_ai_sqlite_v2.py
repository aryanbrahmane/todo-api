"""
Week 3 A2 - AI Version v2 Rematch (Quarantined in ai-version/)
Generated from improved prompt specifying:
- FastAPI lifespan startup initialization (not import-time side effects)
- Context-managed SQLite connections that always close & roll back on errors
- All endpoints (/, /health, /stats, /reset, /tasks with done/search/sort filters)
- RequestValidationError handler returning 400 on missing/invalid body
- Explicit empty 204 Response on DELETE
"""

from contextlib import asynccontextmanager, contextmanager
import os
import sqlite3
from typing import Optional
from fastapi import FastAPI, HTTPException, Query, Request, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel

DB_PATH = os.getenv("AI_TASKS_DB_PATH", "ai_tasks_v2.db")
INITIAL_TASKS = [
    ("Buy groceries", 0),
    ("Complete Backend Assignment", 1),
    ("Review pull requests", 0),
]


@contextmanager
def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db():
    with get_conn() as conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS tasks (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, done INTEGER NOT NULL DEFAULT 0)"
        )
        if conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0] == 0:
            conn.executemany("INSERT INTO tasks (title, done) VALUES (?, ?)", INITIAL_TASKS)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(title="Task API (AI SQLite v2)", lifespan=lifespan)


@app.exception_handler(RequestValidationError)
async def validation_error_handler(_request: Request, _exc: RequestValidationError):
    return JSONResponse(status_code=400, content={"detail": "Invalid request body"})


class TaskCreate(BaseModel):
    title: str


class TaskUpdate(BaseModel):
    title: Optional[str] = None
    done: Optional[bool] = None


def row_to_dict(row: sqlite3.Row) -> dict:
    return {"id": row["id"], "title": row["title"], "done": bool(row["done"])}


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/stats")
def stats():
    with get_conn() as conn:
        row = conn.execute("SELECT COUNT(*) AS total, COALESCE(SUM(done), 0) AS completed FROM tasks").fetchone()
    return {"total": row["total"], "done": row["completed"], "open": row["total"] - row["completed"]}


@app.get("/tasks")
def list_tasks(done: Optional[bool] = Query(None), search: Optional[str] = Query(None)):
    sql = "SELECT id, title, done FROM tasks"
    clauses, params = [], []
    if done is not None:
        clauses.append("done = ?")
        params.append(int(done))
    if search:
        clauses.append("LOWER(title) LIKE LOWER(?)")
        params.append(f"%{search}%")
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    sql += " ORDER BY id ASC"
    with get_conn() as conn:
        rows = conn.execute(sql, params).fetchall()
    return [row_to_dict(r) for r in rows]


@app.get("/tasks/{task_id}")
def get_task(task_id: int):
    with get_conn() as conn:
        row = conn.execute("SELECT id, title, done FROM tasks WHERE id = ?", (task_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail=f"Task {task_id} not found")
    return row_to_dict(row)


@app.post("/tasks", status_code=status.HTTP_201_CREATED)
def create_task(body: TaskCreate):
    clean = body.title.strip()
    if not clean:
        raise HTTPException(status_code=400, detail="Title cannot be empty")
    with get_conn() as conn:
        cur = conn.execute("INSERT INTO tasks (title, done) VALUES (?, 0)", (clean,))
        row = conn.execute("SELECT id, title, done FROM tasks WHERE id = ?", (cur.lastrowid,)).fetchone()
    return row_to_dict(row)


@app.put("/tasks/{task_id}")
def update_task(task_id: int, body: TaskUpdate):
    if body.title is None and body.done is None:
        raise HTTPException(status_code=400, detail="At least one field must be provided")
    with get_conn() as conn:
        row = conn.execute("SELECT id, title, done FROM tasks WHERE id = ?", (task_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail=f"Task {task_id} not found")
        new_title = body.title.strip() if body.title is not None else row["title"]
        if body.title is not None and not new_title:
            raise HTTPException(status_code=400, detail="Title cannot be empty")
        new_done = int(body.done) if body.done is not None else row["done"]
        conn.execute("UPDATE tasks SET title = ?, done = ? WHERE id = ?", (new_title, new_done, task_id))
        updated = conn.execute("SELECT id, title, done FROM tasks WHERE id = ?", (task_id,)).fetchone()
    return row_to_dict(updated)


@app.delete("/tasks/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_task(task_id: int):
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
    if cur.rowcount == 0:
        raise HTTPException(status_code=404, detail=f"Task {task_id} not found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
