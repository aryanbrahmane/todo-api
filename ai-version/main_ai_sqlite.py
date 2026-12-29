"""
Week 3 A2 - AI Version v1 (Quarantined in ai-version/)
Generated from initial prompt:
"Migrate my FastAPI in-memory task CRUD API to Python sqlite3 using tasks.db.
Create a tasks table (id, title, done) if missing, seed 3 example tasks only when
the table is empty, keep GET /tasks, GET /tasks/{id}, POST /tasks, PUT /tasks/{id},
and DELETE /tasks/{id} working with parameterized SQL queries, and return 400 on
empty title and 404 when a task ID is not found."
"""

import sqlite3
from typing import Optional
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

app = FastAPI(title="Task API (AI SQLite v1)")
DB_FILE = "ai_tasks_v1.db"


def get_conn():
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    return conn


def setup_db():
    conn = get_conn()
    conn.execute(
        "CREATE TABLE IF NOT EXISTS tasks (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, done INTEGER NOT NULL DEFAULT 0)"
    )
    count = conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0]
    if count == 0:
        conn.executemany(
            "INSERT INTO tasks (title, done) VALUES (?, ?)",
            [
                ("Buy groceries", 0),
                ("Complete Backend Assignment", 1),
                ("Review pull requests", 0),
            ],
        )
    conn.commit()
    conn.close()


setup_db()


class TaskCreate(BaseModel):
    title: str


class TaskUpdate(BaseModel):
    title: Optional[str] = None
    done: Optional[bool] = None


@app.get("/tasks")
def get_tasks():
    conn = get_conn()
    rows = conn.execute("SELECT id, title, done FROM tasks").fetchall()
    conn.close()
    return [{"id": r["id"], "title": r["title"], "done": bool(r["done"])} for r in rows]


@app.get("/tasks/{task_id}")
def get_task(task_id: int):
    conn = get_conn()
    row = conn.execute("SELECT id, title, done FROM tasks WHERE id = ?", (task_id,)).fetchone()
    conn.close()
    if not row:
        raise HTTPException(status_code=404, detail="Task not found")
    return {"id": row["id"], "title": row["title"], "done": bool(row["done"])}


@app.post("/tasks", status_code=201)
def create_task(body: TaskCreate):
    if not body.title.strip():
        raise HTTPException(status_code=400, detail="Title cannot be empty")
    conn = get_conn()
    cur = conn.execute("INSERT INTO tasks (title, done) VALUES (?, 0)", (body.title.strip(),))
    conn.commit()
    new_id = cur.lastrowid
    row = conn.execute("SELECT id, title, done FROM tasks WHERE id = ?", (new_id,)).fetchone()
    conn.close()
    return {"id": row["id"], "title": row["title"], "done": bool(row["done"])}


@app.put("/tasks/{task_id}")
def update_task(task_id: int, body: TaskUpdate):
    conn = get_conn()
    row = conn.execute("SELECT id, title, done FROM tasks WHERE id = ?", (task_id,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="Task not found")
    new_title = body.title.strip() if body.title is not None else row["title"]
    if body.title is not None and not new_title:
        conn.close()
        raise HTTPException(status_code=400, detail="Title cannot be empty")
    new_done = int(body.done) if body.done is not None else row["done"]
    conn.execute("UPDATE tasks SET title = ?, done = ? WHERE id = ?", (new_title, new_done, task_id))
    conn.commit()
    updated = conn.execute("SELECT id, title, done FROM tasks WHERE id = ?", (task_id,)).fetchone()
    conn.close()
    return {"id": updated["id"], "title": updated["title"], "done": bool(updated["done"])}


@app.delete("/tasks/{task_id}", status_code=204)
def delete_task(task_id: int):
    conn = get_conn()
    cur = conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
    conn.commit()
    conn.close()
    if cur.rowcount == 0:
        raise HTTPException(status_code=404, detail="Task not found")
