"""
A4 AI Version v1 (Quarantined in ai-version/)
Prompt used:
"Build a Python FastAPI server using Supabase Auth (supabase SDK) with .env config
for SUPABASE_URL and SUPABASE_KEY. Implement POST /auth/signup (201), POST /auth/login (200),
POST /auth/logout (204), GET /public/info (200), and GET /protected/profile (200)
protected by a reusable Bearer token verification dependency returning 401 on missing
or invalid tokens, with Swagger UI Bearer auth enabled."
"""

import os
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel
from supabase import create_client

load_dotenv()

SUPABASE_URL = os.getenv("SUPABASE_URL", "")
SUPABASE_KEY = os.getenv("SUPABASE_KEY", "")
supabase = create_client(SUPABASE_URL, SUPABASE_KEY) if SUPABASE_URL and SUPABASE_KEY else None

app = FastAPI(title="Auth API (AI v1)")


class Credentials(BaseModel):
    email: str
    password: str


def verify_user(authorization: str = Header(None)):
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Access token required")
    token = authorization.split(" ")[1]
    try:
        res = supabase.auth.get_user(token)
        return res.user
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid or expired token")


@app.post("/auth/signup", status_code=201)
def signup(body: Credentials):
    res = supabase.auth.sign_up({"email": body.email, "password": body.password})
    return {"user": res.user}


@app.post("/auth/login")
def login(body: Credentials):
    try:
        res = supabase.auth.sign_in_with_password({"email": body.email, "password": body.password})
        return {"access_token": res.session.access_token, "refresh_token": res.session.refresh_token}
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid login credentials")


@app.post("/auth/logout", status_code=204)
def logout(_user=Depends(verify_user)):
    supabase.auth.sign_out()


@app.get("/public/info")
def public_info():
    return {"message": "Welcome stranger! This info is public."}


@app.get("/protected/profile")
def profile(user=Depends(verify_user)):
    return {"user": user}
