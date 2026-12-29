"""
Week 3 Assignment A2
Database-Backed CRUD API with FastAPI & SQLite
"""

from contextlib import asynccontextmanager
from typing import Optional
from fastapi import FastAPI, HTTPException, Request, status, Query
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from database import create_task as db_create_task, get_task_by_id, init_db, list_tasks


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initializes SQLite schema and initial seed data on startup."""
    init_db()
    yield


app = FastAPI(
    title="Task Management API",
    description="A lightweight SQLite-backed CRUD REST API for task management.",
    version="1.0.0",
    lifespan=lifespan,
)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(_request: Request, exc: RequestValidationError):
    """Returns 400 Bad Request for invalid or missing request body fields."""
    return JSONResponse(
        status_code=status.HTTP_400_BAD_REQUEST,
        content={"detail": "Invalid request body", "errors": exc.errors()},
    )

# Models
class TaskCreate(BaseModel):
    title: str = Field(..., description="The title of the task. Cannot be empty or whitespace.")

class TaskUpdate(BaseModel):
    title: Optional[str] = Field(None, description="Updated title for the task.")
    done: Optional[bool] = Field(None, description="Completion status of the task.")

# Initial Dataset
INITIAL_TASKS = [
    {"id": 1, "title": "Buy groceries", "done": False},
    {"id": 2, "title": "Complete Backend Assignment", "done": True},
    {"id": 3, "title": "Review pull requests", "done": False},
]

tasks_db = [task.copy() for task in INITIAL_TASKS]

# Routes
@app.get("/", summary="Root Endpoint", tags=["Meta"])
def get_root():
    """Returns basic metadata and endpoint list."""
    return {
        "name": "Task API",
        "version": "1.0.0",
        "endpoints": ["/tasks", "/health", "/stats", "/reset"]
    }

@app.get("/health", summary="Health Check", tags=["Meta"])
def get_health():
    """Returns the operational status of the service."""
    return {"status": "ok"}

@app.get("/stats", summary="Get Task Statistics", tags=["Analytics"])
def get_stats():
    """Computes total, completed, and open task counts dynamically."""
    total = len(tasks_db)
    completed = sum(1 for t in tasks_db if t["done"])
    open_tasks = total - completed
    return {
        "total": total,
        "done": completed,
        "open": open_tasks
    }

@app.post("/reset", summary="Reset Database to Default State", tags=["Admin"])
def reset_tasks():
    """Restores initial example dataset (Useful for test automated flows)."""
    global tasks_db
    tasks_db = [task.copy() for task in INITIAL_TASKS]
    return {"message": "Database reset successfully", "count": len(tasks_db)}

@app.get("/tasks", summary="List & Filter Tasks", tags=["Tasks"])
def get_tasks(
    done: Optional[bool] = Query(None, description="Filter by completion status"),
    search: Optional[str] = Query(None, description="Case-insensitive search by title substring")
):
    """Retrieves tasks with optional query filters from SQLite."""
    return list_tasks(done=done, search=search)

@app.get("/tasks/{task_id}", summary="Get Single Task", tags=["Tasks"])
def get_task(task_id: int):
    """Fetches task details by ID from SQLite."""
    task = get_task_by_id(task_id)
    if task is not None:
        return task
    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail=f"Task {task_id} not found"
    )

@app.post("/tasks", status_code=status.HTTP_201_CREATED, summary="Create Task", tags=["Tasks"])
def create_task(task_in: TaskCreate):
    """Creates a new task in SQLite after verifying input validity."""
    clean_title = task_in.title.strip()
    if not clean_title:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Title is required and cannot be empty"
        )

    return db_create_task(clean_title)

@app.put("/tasks/{task_id}", summary="Update Task", tags=["Tasks"])
def update_task(task_id: int, task_in: TaskUpdate):
    """Updates existing task fields."""
    for task in tasks_db:
        if task["id"] == task_id:
            if task_in.title is not None:
                clean_title = task_in.title.strip()
                if not clean_title:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Title cannot be empty"
                    )
                task["title"] = clean_title
            if task_in.done is not None:
                task["done"] = task_in.done
            return task
            
    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail=f"Task {task_id} not found"
    )

@app.delete("/tasks/{task_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete Task", tags=["Tasks"])
def delete_task(task_id: int):
    """Deletes a task by ID."""
    for index, task in enumerate(tasks_db):
        if task["id"] == task_id:
            tasks_db.pop(index)
            return
            
    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail=f"Task {task_id} not found"
    )