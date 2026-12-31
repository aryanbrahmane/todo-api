"""
A4 AI Version v2 Rematch (Quarantined in ai-version/)
Improved prompt specified: ClientOptions(persist_session=False), HTTPBearer(auto_error=False)
for Swagger UI padlock, RequestValidationError -> 400 with {'error': ...}, safe empty-Bearer
parsing, admin.sign_out(token) using the caller's verified JWT, and second protected route.
"""

import os
from typing import Optional
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Request, Response, Security, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel
from supabase import ClientOptions, create_client
from supabase_auth.errors import AuthApiError

load_dotenv()

SUPABASE_URL = os.getenv("SUPABASE_URL", "")
SUPABASE_KEY = os.getenv("SUPABASE_KEY", "")
supabase = (
    create_client(
        SUPABASE_URL,
        SUPABASE_KEY,
        options=ClientOptions(auto_refresh_token=False, persist_session=False),
    )
    if SUPABASE_URL and SUPABASE_KEY
    else None
)

app = FastAPI(title="Auth API (AI v2)")
bearer = HTTPBearer(auto_error=False)


class AuthErr(Exception):
    def __init__(self, code: int, msg: str):
        self.code = code
        self.msg = msg


@app.exception_handler(AuthErr)
async def handle_auth_err(_req: Request, exc: AuthErr):
    return JSONResponse(status_code=exc.code, content={"error": exc.msg})


@app.exception_handler(RequestValidationError)
async def handle_validation(_req: Request, _exc: RequestValidationError):
    return JSONResponse(status_code=400, content={"error": "Invalid request body"})


class Credentials(BaseModel):
    email: Optional[str] = None
    password: Optional[str] = None


def get_user_ctx(creds: Optional[HTTPAuthorizationCredentials] = Security(bearer)):
    if creds is None or creds.scheme.lower() != "bearer" or not creds.credentials.strip():
        raise AuthErr(401, "Access token required")
    token = creds.credentials.strip()
    try:
        res = supabase.auth.get_user(token)
        if not res or not res.user:
            raise AuthErr(401, "Invalid or expired token")
        return {"user": res.user, "token": token}
    except AuthApiError:
        raise AuthErr(401, "Invalid or expired token")


@app.post("/auth/signup", status_code=status.HTTP_201_CREATED)
def signup(body: Credentials):
    if not (body.email or "").strip() or not (body.password or "").strip():
        raise AuthErr(400, "Email and password are required")
    try:
        res = supabase.auth.sign_up({"email": body.email.strip(), "password": body.password})
        return {"user": res.user}
    except AuthApiError as exc:
        raise AuthErr(400, exc.message)


@app.post("/auth/login")
def login(body: Credentials):
    if not (body.email or "").strip() or not (body.password or "").strip():
        raise AuthErr(400, "Email and password are required")
    try:
        res = supabase.auth.sign_in_with_password({"email": body.email.strip(), "password": body.password})
        return {"access_token": res.session.access_token, "refresh_token": res.session.refresh_token}
    except AuthApiError:
        raise AuthErr(401, "Invalid login credentials")


@app.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(ctx=Depends(get_user_ctx)):
    supabase.auth.admin.sign_out(ctx["token"], "global")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@app.get("/public/info")
def public_info():
    return {"message": "Welcome stranger! This info is public."}


@app.get("/protected/profile")
def profile(ctx=Depends(get_user_ctx)):
    return {"user": ctx["user"]}


@app.get("/protected/dashboard")
def dashboard(ctx=Depends(get_user_ctx)):
    return {"message": "Dashboard access granted", "user": ctx["user"]}
