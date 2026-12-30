"""
A3 AI Version v1 (Quarantined in ai-version/)
Prompt used:
"Containerize my FastAPI task CRUD API with PostgreSQL using psycopg and Docker Compose.
Read DATABASE_URL from .env, create the tasks table (id, title, done) if missing, seed
3 tasks only if the table is empty, implement GET /tasks, GET /tasks/{id}, POST /tasks,
PUT /tasks/{id}, and DELETE /tasks/{id} using parameterized queries, return 400 on
empty title and 404 on unknown id, and store Postgres data in a named volume."
"""

import os
import psycopg
from psycopg.rows import dict_row
from typing import Optional
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://postgres:dev@localhost:5432/tasks")
app = FastAPI(title="Task API (AI Postgres v1)")


def get_conn():
    return psycopg.connect(DATABASE_URL, row_factory=dict_row)


def init_db():
    with get_conn() as conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS tasks (id SERIAL PRIMARY KEY, title TEXT NOT NULL, done BOOLEAN NOT NULL DEFAULT FALSE)"
        )
        cnt = conn.execute("SELECT COUNT(*) AS cnt FROM tasks").fetchone()["cnt"]
        if cnt == 0:
            with conn.cursor() as cur:
                cur.executemany(
                    "INSERT INTO tasks (title, done) VALUES (%s, %s)",
                    [("Buy groceries", False), ("Complete Backend Assignment", True), ("Review pull requests", False)],
                )


init_db()


class TaskCreate(BaseModel):
    title: str


class TaskUpdate(BaseModel):
    title: Optional[str] = None
    done: Optional[bool] = None


@app.get("/tasks")
def list_tasks():
    with get_conn() as conn:
        return conn.execute("SELECT id, title, done FROM tasks ORDER BY id").fetchall()


@app.get("/tasks/{task_id}")
def get_task(task_id: int):
    with get_conn() as conn:
        row = conn.execute("SELECT id, title, done FROM tasks WHERE id = %s", (task_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Task not found")
    return row


@app.post("/tasks", status_code=201)
def create_task(body: TaskCreate):
    title = body.title.strip()
    if not title:
        raise HTTPException(status_code=400, detail="Title cannot be empty")
    with get_conn() as conn:
        row = conn.execute(
            "INSERT INTO tasks (title, done) VALUES (%s, %s) RETURNING id, title, done",
            (title, False),
        ).fetchone()
    return row


@app.put("/tasks/{task_id}")
def update_task(task_id: int, body: TaskUpdate):
    with get_conn() as conn:
        existing = conn.execute("SELECT id, title, done FROM tasks WHERE id = %s", (task_id,)).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Task not found")
        new_title = body.title.strip() if body.title is not None else existing["title"]
        if body.title is not None and not new_title:
            raise HTTPException(status_code=400, detail="Title cannot be empty")
        new_done = body.done if body.done is not None else existing["done"]
        row = conn.execute(
            "UPDATE tasks SET title = %s, done = %s WHERE id = %s RETURNING id, title, done",
            (new_title, new_done, task_id),
        ).fetchone()
    return row


@app.delete("/tasks/{task_id}", status_code=204)
def delete_task(task_id: int):
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM tasks WHERE id = %s", (task_id,))
    if cur.rowcount == 0:
        raise HTTPException(status_code=404, detail="Task not found")
