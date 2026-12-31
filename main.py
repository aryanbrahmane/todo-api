"""
Week 2 / Assignment A4
Authenticated CRUD & Auth API with FastAPI, PostgreSQL & Supabase Auth
"""

from contextlib import asynccontextmanager
from typing import Optional
from fastapi import FastAPI, HTTPException, Request, Response, status, Query
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from auth import init_supabase
from database import (
    check_db_health,
    create_task as db_create_task,
    delete_task as db_delete_task,
    get_stats as db_get_stats,
    get_task_by_id,
    init_db,
    list_tasks,
    reset_tasks as db_reset_tasks,
    update_task as db_update_task,
)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initializes PostgreSQL schema/seed data and Supabase client on startup."""
    init_db()
    init_supabase()
    yield


app = FastAPI(
    title="Task Management & Auth API",
    description="A containerized PostgreSQL CRUD & Supabase-authenticated REST API.",
    version="1.1.0",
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
    """Verifies API and PostgreSQL database connectivity with SELECT 1."""
    try:
        if check_db_health():
            return {"status": "ok", "db": "ok"}
    except Exception:
        pass
    raise HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail="Database health check failed",
    )

@app.get("/stats", summary="Get Task Statistics", tags=["Analytics"])
def get_stats():
    """Computes total, completed, and open task counts dynamically in PostgreSQL."""
    return db_get_stats()

@app.post("/reset", summary="Reset Database to Default State", tags=["Admin"])
def reset_tasks():
    """Restores initial example dataset in PostgreSQL (Useful for test automated flows)."""
    count = db_reset_tasks()
    return {"message": "Database reset successfully", "count": count}

@app.get("/tasks", summary="List & Filter Tasks", tags=["Tasks"])
def get_tasks(
    done: Optional[bool] = Query(None, description="Filter by completion status"),
    search: Optional[str] = Query(None, description="Case-insensitive search by title substring"),
    sort: Optional[str] = Query(None, description="Optional sort order: 'id' (default) or 'title'")
):
    """Retrieves tasks with optional query filters and sorting from PostgreSQL."""
    if sort is not None and sort not in {"id", "title"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid sort parameter. Allowed values: 'id', 'title'"
        )
    return list_tasks(done=done, search=search, sort=sort)

@app.get("/tasks/{task_id}", summary="Get Single Task", tags=["Tasks"])
def get_task(task_id: int):
    """Fetches task details by ID from PostgreSQL."""
    task = get_task_by_id(task_id)
    if task is not None:
        return task
    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail=f"Task {task_id} not found"
    )

@app.post("/tasks", status_code=status.HTTP_201_CREATED, summary="Create Task", tags=["Tasks"])
def create_task(task_in: TaskCreate):
    """Creates a new task in PostgreSQL after verifying input validity."""
    clean_title = task_in.title.strip()
    if not clean_title:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Title is required and cannot be empty"
        )

    return db_create_task(clean_title)

@app.put("/tasks/{task_id}", summary="Update Task", tags=["Tasks"])
def update_task(task_id: int, task_in: TaskUpdate):
    """Updates existing task fields in PostgreSQL."""
    if task_in.title is None and task_in.done is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="At least one field ('title' or 'done') must be provided"
        )

    clean_title: Optional[str] = None
    if task_in.title is not None:
        clean_title = task_in.title.strip()
        if not clean_title:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Title cannot be empty"
            )

    updated = db_update_task(task_id, title=clean_title, done=task_in.done)
    if updated is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Task {task_id} not found"
        )
    return updated

@app.delete("/tasks/{task_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete Task", tags=["Tasks"])
def delete_task(task_id: int):
    """Deletes a task by ID from PostgreSQL."""
    if not db_delete_task(task_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Task {task_id} not found"
        )
    return Response(status_code=status.HTTP_204_NO_CONTENT)