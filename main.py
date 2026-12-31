"""
Week 2 / Assignment A4
Authenticated CRUD & Auth API with FastAPI, PostgreSQL & Supabase Auth
"""

from contextlib import asynccontextmanager
from typing import Optional
from fastapi import Depends, FastAPI, HTTPException, Request, Response, status, Query
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from auth import (
    AuthContext,
    AuthServiceError,
    get_current_user,
    init_supabase,
    login_rate_limiter,
    login_user,
    logout_user,
    refresh_user_session,
    require_admin,
    signup_user,
)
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
        content={
            "error": "Invalid request body",
            "detail": "Invalid request body",
            "errors": exc.errors(),
        },
    )


@app.exception_handler(AuthServiceError)
async def auth_service_exception_handler(_request: Request, exc: AuthServiceError):
    """Returns structured JSON error payloads for authentication/authorization failures."""
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": exc.message},
    )

# Models
class AuthCredentials(BaseModel):
    email: Optional[str] = Field(None, description="User email address.")
    password: Optional[str] = Field(None, description="User password.")

class RefreshTokenRequest(BaseModel):
    refresh_token: Optional[str] = Field(None, description="Supabase refresh token.")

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
        "name": "Task Management & Auth API",
        "version": "1.1.0",
        "endpoints": [
            "/auth/signup",
            "/auth/login",
            "/auth/refresh",
            "/auth/logout",
            "/public/info",
            "/protected/profile",
            "/protected/dashboard",
            "/protected/admin",
            "/tasks",
            "/health",
            "/stats",
            "/reset",
        ],
    }


@app.post("/auth/signup", status_code=status.HTTP_201_CREATED, summary="Sign Up", tags=["Auth"])
def auth_signup(credentials: AuthCredentials):
    """Registers a new user account via Supabase Auth."""
    email = (credentials.email or "").strip()
    password = credentials.password or ""
    if not email or not password.strip():
        raise AuthServiceError(
            status.HTTP_400_BAD_REQUEST,
            "Email and password are required",
        )
    return signup_user(email, password)


@app.post("/auth/login", summary="Log In", tags=["Auth"])
def auth_login(credentials: AuthCredentials, request: Request):
    """Authenticates a user via Supabase Auth and returns a JWT access token."""
    email = (credentials.email or "").strip()
    password = credentials.password or ""
    if not email or not password.strip():
        raise AuthServiceError(
            status.HTTP_400_BAD_REQUEST,
            "Email and password are required",
        )

    client_ip = request.client.host if request.client else "unknown"
    login_rate_limiter.check(client_ip)
    try:
        tokens = login_user(email, password)
    except AuthServiceError as exc:
        if exc.status_code == status.HTTP_401_UNAUTHORIZED:
            login_rate_limiter.record_failure(client_ip)
        raise

    login_rate_limiter.reset(client_ip)
    return tokens


@app.post("/auth/refresh", summary="Refresh Access Token", tags=["Auth"])
def auth_refresh(payload: RefreshTokenRequest):
    """Exchanges a Supabase refresh token for a fresh access token."""
    refresh_token = (payload.refresh_token or "").strip()
    if not refresh_token:
        raise AuthServiceError(
            status.HTTP_400_BAD_REQUEST,
            "Refresh token is required",
        )
    return refresh_user_session(refresh_token)


@app.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT, summary="Log Out", tags=["Auth"])
def auth_logout(auth_ctx: AuthContext = Depends(get_current_user)):
    """Revokes the authenticated user's Supabase session."""
    logout_user(auth_ctx.token)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@app.get("/public/info", summary="Public Info", tags=["Public"])
def get_public_info():
    """Publicly accessible endpoint requiring no authentication."""
    return {"message": "Welcome stranger! This info is public."}


@app.get("/protected/profile", summary="Get Protected Profile", tags=["Protected"])
def get_protected_profile(auth_ctx: AuthContext = Depends(get_current_user)):
    """Returns verified user metadata using the reusable auth dependency."""
    return {"user": auth_ctx.user}


@app.get("/protected/dashboard", summary="Get Protected Dashboard", tags=["Protected"])
def get_protected_dashboard(auth_ctx: AuthContext = Depends(get_current_user)):
    """Second protected endpoint guarded by the same reusable auth dependency."""
    return {
        "message": f"Welcome to your dashboard, {auth_ctx.user.get('email')}!",
        "user": auth_ctx.user,
    }


@app.get("/protected/admin", summary="Admin Only Area", tags=["Protected"])
def get_protected_admin(auth_ctx: AuthContext = Depends(require_admin)):
    """Demonstrates 403 Forbidden for authenticated non-admin users."""
    return {
        "message": "Welcome, admin.",
        "user": auth_ctx.user,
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