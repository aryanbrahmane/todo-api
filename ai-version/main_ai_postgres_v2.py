"""
A3 AI Version v2 Rematch (Quarantined in ai-version/)
Improved prompt specified: FastAPI lifespan + connection retry loop, no hardcoded
credential fallbacks, RequestValidationError -> 400 handler, GET /health SELECT 1,
GET /stats, query filters (?done, ?search), and compose healthcheck dependency.
"""

from contextlib import asynccontextmanager, contextmanager
import os
import time
from typing import Optional

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query, Request, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
import psycopg
from psycopg.rows import dict_row
from pydantic import BaseModel

load_dotenv()


def get_db_url() -> str:
    url = os.getenv("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL environment variable is required")
    return url


@contextmanager
def get_conn():
    conn = psycopg.connect(get_db_url(), row_factory=dict_row)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    for attempt in range(10):
        try:
            with get_conn() as conn:
                conn.execute(
                    "CREATE TABLE IF NOT EXISTS tasks (id SERIAL PRIMARY KEY, title TEXT NOT NULL, done BOOLEAN NOT NULL DEFAULT FALSE)"
                )
                if conn.execute("SELECT COUNT(*) AS cnt FROM tasks").fetchone()["cnt"] == 0:
                    with conn.cursor() as cur:
                        cur.executemany(
                            "INSERT INTO tasks (title, done) VALUES (%s, %s)",
                            [("Buy groceries", False), ("Complete Backend Assignment", True), ("Review pull requests", False)],
                        )
            return
        except psycopg.OperationalError:
            if attempt == 9:
                raise
            time.sleep(1.5)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(title="Task API (AI Postgres v2)", lifespan=lifespan)


@app.exception_handler(RequestValidationError)
async def validation_handler(_request: Request, _exc: RequestValidationError):
    return JSONResponse(status_code=400, content={"detail": "Invalid request body"})


class TaskCreate(BaseModel):
    title: str


class TaskUpdate(BaseModel):
    title: Optional[str] = None
    done: Optional[bool] = None


@app.get("/health")
def health():
    with get_conn() as conn:
        conn.execute("SELECT 1").fetchone()
    return {"status": "ok", "db": "ok"}


@app.get("/stats")
def stats():
    with get_conn() as conn:
        row = conn.execute("SELECT COUNT(*) AS total, COUNT(*) FILTER (WHERE done) AS done FROM tasks").fetchone()
    return {"total": row["total"], "done": row["done"], "open": row["total"] - row["done"]}


@app.get("/tasks")
def list_tasks(done: Optional[bool] = Query(None), search: Optional[str] = Query(None)):
    sql = "SELECT id, title, done FROM tasks"
    clauses, params = [], []
    if done is not None:
        clauses.append("done = %s")
        params.append(done)
    if search:
        clauses.append("title ILIKE %s")
        params.append(f"%{search}%")
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    sql += " ORDER BY id ASC"
    with get_conn() as conn:
        return conn.execute(sql, params).fetchall()


@app.get("/tasks/{task_id}")
def get_task(task_id: int):
    with get_conn() as conn:
        row = conn.execute("SELECT id, title, done FROM tasks WHERE id = %s", (task_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail=f"Task {task_id} not found")
    return row


@app.post("/tasks", status_code=status.HTTP_201_CREATED)
def create_task(body: TaskCreate):
    title = body.title.strip()
    if not title:
        raise HTTPException(status_code=400, detail="Title cannot be empty")
    with get_conn() as conn:
        return conn.execute(
            "INSERT INTO tasks (title, done) VALUES (%s, %s) RETURNING id, title, done",
            (title, False),
        ).fetchone()


@app.put("/tasks/{task_id}")
def update_task(task_id: int, body: TaskUpdate):
    if body.title is None and body.done is None:
        raise HTTPException(status_code=400, detail="At least one field must be provided")
    title = body.title.strip() if body.title is not None else None
    if body.title is not None and not title:
        raise HTTPException(status_code=400, detail="Title cannot be empty")
    with get_conn() as conn:
        row = conn.execute(
            "UPDATE tasks SET title = COALESCE(%s, title), done = COALESCE(%s, done) WHERE id = %s RETURNING id, title, done",
            (title, body.done, task_id),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail=f"Task {task_id} not found")
    return row


@app.delete("/tasks/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_task(task_id: int):
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM tasks WHERE id = %s", (task_id,))
    if cur.rowcount == 0:
        raise HTTPException(status_code=404, detail=f"Task {task_id} not found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
