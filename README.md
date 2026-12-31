# FlyRank Backend Track - Task Management & Auth API (A1 -> A2 -> A3 -> A4)

A containerized, Supabase-authenticated REST API built with **Python 3**, **FastAPI**, **PostgreSQL**, **Supabase Auth**, and **Docker Compose**.

This repository tracks all four assignments across the FlyRank Backend Track:
- **A1:** In-memory Python list (volatile on restart)
- **A2:** Local SQLite file (`tasks.db`)
- **A3:** Containerized PostgreSQL server + FastAPI (`docker compose up`)
- **A4 (Current):** Supabase Auth (JWT sign up, log in, log out, token refresh), reusable `HTTPBearer` FastAPI middleware dependency, protected/admin routes, rate-limited login, and Swagger Bearer authentication.

---

## Quickstart Guide

### 1. Supabase Setup (Free Tier)
1. Create a free project at [supabase.com](https://supabase.com) (e.g., `Auth-Practice`).
2. Under **Project Settings -> API**, copy your **Project URL** (`SUPABASE_URL`) and **anon public key** (`SUPABASE_KEY`).
   > **Security rule:** Never use or commit the `service_role` key—only the `anon` key belongs in `SUPABASE_KEY`.
3. Under **Authentication -> Sign In / Providers -> Email**, turn **Confirm email** off for local testing so fresh signups can log in immediately.

### 2. Configure `.env` (Never Commit `.env`)
```bash
git clone https://github.com/aryanbrahmane/todo-api.git
cd todo-api
cp .env.example .env
```
Fill in your real values in `.env` (`.env` is git-ignored; see [`.env.example`](.env.example)):

| Variable | Purpose | Example |
| :--- | :--- | :--- |
| `SUPABASE_URL` | Your Supabase Project URL | `https://xyzcompany.supabase.co` |
| `SUPABASE_KEY` | Your Supabase `anon` public key | `eyJhbGciOi...` |
| `ADMIN_EMAIL` | Optional email granted access to `GET /protected/admin` | `admin@example.com` |
| `POSTGRES_USER` | PostgreSQL username for the `db` container | `postgres` |
| `POSTGRES_PASSWORD` | PostgreSQL password | `changeme` |
| `POSTGRES_DB` | PostgreSQL database name | `tasks` |
| `DATABASE_URL` | Connection string when running API locally | `postgresql://postgres:changeme@localhost:5432/tasks` |

### 3. Run the API (One Command)
- **Option A — Full containerized stack (FastAPI + PostgreSQL):**
  ```bash
  docker compose up --build
  ```
- **Option B — Run FastAPI locally (with Postgres running in Docker):**
  ```bash
  uvicorn main:app --reload
  ```
- **API URL:** `http://localhost:8000`
- **Swagger UI (with Authorize padlock):** `http://localhost:8000/docs`

### 4. Run Automated Tests
```bash
python test_api.py
```

---

## API Reference Table

| Method | Endpoint | Auth Required | Description | Status Codes |
| :--- | :--- | :--- | :--- | :--- |
| `POST` | `/auth/signup` | No | Register a new account via Supabase Auth | `201`, `400` |
| `POST` | `/auth/login` | No | Log in & receive JWT `access_token` + `refresh_token` (rate-limited) | `200`, `400`, `401`, `429` |
| `POST` | `/auth/refresh` | No | Exchange `refresh_token` for a new `access_token` | `200`, `400`, `401` |
| `POST` | `/auth/logout` | **Bearer JWT** | End user's Supabase session | `204`, `401` |
| `GET` | `/public/info` | No | Public open endpoint | `200` |
| `GET` | `/protected/profile` | **Bearer JWT** | Read verified user metadata (`id`, `email`, `created_at`, `role`) | `200`, `401` |
| `GET` | `/protected/dashboard` | **Bearer JWT** | Second protected endpoint guarded by `Depends(get_current_user)` | `200`, `401` |
| `GET` | `/protected/admin` | **Bearer JWT + Admin** | Admin-only endpoint demonstrating `401` vs `403` | `200`, `401`, `403` |
| `GET` | `/` | No | API Metadata | `200` |
| `GET` | `/health` | No | App + PostgreSQL `SELECT 1` Health Check | `200`, `503` |
| `GET` | `/stats` | No | Task Counts (`total`, `done`, `open`) | `200` |
| `POST` | `/reset` | No | Restore Initial 3 Seeded Tasks | `200` |
| `GET` | `/tasks` | No | List Tasks (`?done=true`, `?search=term`, `?sort=title`) | `200`, `400` |
| `GET` | `/tasks/{id}` | No | Get Task Details | `200`, `404` |
| `POST` | `/tasks` | No | Create New Task | `201`, `400` |
| `PUT` | `/tasks/{id}` | No | Update Task (`title`, `done`) | `200`, `400`, `404` |
| `DELETE` | `/tasks/{id}` | No | Delete Task | `204`, `404` |

### Sample Auth Flow (`curl -i`)
```bash
# 1. Sign up
curl -i -X POST http://localhost:8000/auth/signup \
  -H "Content-Type: application/json" \
  -d '{"email":"test@example.com","password":"password123"}'

# 2. Log in to receive access_token
curl -i -X POST http://localhost:8000/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"test@example.com","password":"password123"}'

# 3. Call protected endpoint (200 with valid token, 401 without or tampered)
curl -i http://localhost:8000/protected/profile \
  -H "Authorization: Bearer <YOUR_ACCESS_TOKEN>"
```

### Swagger UI Bearer Auth Screenshot
> **Action required after adding your Supabase credentials to `.env`:** Open `http://localhost:8000/docs`, click **Authorize**, paste your `access_token`, execute `GET /protected/profile`, save the screenshot as `swagger-auth.png` in the repo root, and replace this placeholder:
>
> `![Swagger UI Bearer Auth](swagger-auth.png)`

---

## Security & Stretch Notes (A4)

- **Never Roll Your Own Auth:** Passwords are never stored or hashed on this server—`auth.py` forwards credentials directly to Supabase Auth (`sign_up`, `sign_in_with_password`) and verifies incoming JWTs via `supabase.auth.get_user(token)`.
- **`401` vs `403` (`GET /protected/admin`):** `401 Unauthorized` means *"I don't know who you are"* (missing, malformed, or invalid/expired token), while `403 Forbidden` means *"I verified who you are, and you still don't have permission"* (authenticated non-admin calling `/protected/admin`).
- **Why Access Tokens Are Short-Lived (`POST /auth/refresh`):** Because stateless JWTs stay valid until expiration unless checked remotely, keeping access tokens short-lived limits the blast radius of a leaked token while refresh tokens smoothly mint new access tokens.
- **Why Brute-Force Rate Limiting Lives on `POST /auth/login`:** Limiting failed login attempts per client (`429 Too Many Requests` after 5 failures in 60s) blocks automated password-guessing attacks before they can hammer the Identity Provider.
- **What's Inside a JWT (`jwt.io`) & Logout Caveat:** A JWT's header and payload are Base64URL-encoded—anyone holding the token can decode and read claims like `sub`, `email`, and `exp`, so secrets must never be placed inside a JWT. Signing out (`POST /auth/logout`) revokes the session on Supabase's server, which is why `supabase.auth.get_user(token)` (a live check) catches revoked sessions whereas purely offline signature checks cannot.

---

## A4 AI Rematch (AI vs Me — Supabase Auth & Protected Routes)

Quarantined AI-generated auth APIs live in [`ai-version/main_ai_auth.py`](ai-version/main_ai_auth.py) (v1) and [`ai-version/main_ai_auth_v2.py`](ai-version/main_ai_auth_v2.py) (v2), while the hand-built stack ([`auth.py`](auth.py), [`main.py`](main.py)) stays untouched.

- **Initial Prompt Used (v1):**
  > "Build a Python FastAPI server using Supabase Auth (supabase SDK) with .env config for SUPABASE_URL and SUPABASE_KEY. Implement POST /auth/signup (201), POST /auth/login (200), POST /auth/logout (204), GET /public/info (200), and GET /protected/profile (200) protected by a reusable Bearer token verification dependency returning 401 on missing or invalid tokens, with Swagger UI Bearer auth enabled."
- **Concrete Findings (`git diff --no-index auth.py ai-version/main_ai_auth.py` & live TestClient checks):**
  1. **Token extraction & empty-token bug:** `v1` used `Header(None)` + `authorization.startswith("Bearer ")` without stripping or checking `if not token`, and trusted `res.user` without checking `if not res or not res.user`. Sending `"Authorization: Bearer "` extracted `""` and skipped the missing-token `401` guard.
  2. **Missing Swagger padlock & `422` instead of `400`:** Because `v1` used `Header(None)` instead of FastAPI's `HTTPBearer`, `/openapi.json` had `securitySchemes: []` (no **Authorize** button in `/docs`), and `POST /auth/signup` with `{}` returned `422` instead of `400`.
  3. **Shared session / logout flaw & missing `ClientOptions`:** `v1` initialized `create_client()` with default `persist_session=True` (unsafe across concurrent users on a backend server) and called `supabase.auth.sign_out()` without passing the caller's verified JWT (`admin.sign_out(token)`). It also omitted `GET /protected/dashboard`, `/auth/refresh`, `/protected/admin`, and login rate limiting because the prompt didn't name them.
- **Rematch (v2):** Updating the prompt to specify `ClientOptions(persist_session=False)`, `HTTPBearer(auto_error=False)`, `RequestValidationError` -> `400`, explicit empty-token + `res.user` checks, `admin.sign_out(token)`, and `GET /protected/dashboard` produced [`ai-version/main_ai_auth_v2.py`](ai-version/main_ai_auth_v2.py), which passed `400` on `{}`, `401` on `"Bearer "`, and exposed `HTTPBearer` in `/openapi.json`.

---

## Previous Assignment History (A1–A3)

### A3 PostgreSQL Screenshot
```bash
docker compose exec db psql -U postgres -d tasks -c "\dt" -c "SELECT * FROM tasks;"
```
![PostgreSQL tasks table](postgres-db.png)

### A3 AI Rematch (AI vs Me — Containerized PostgreSQL)
Quarantined AI stack files live in [`ai-version/`](ai-version/) (`main_ai_postgres.py`, `Dockerfile.ai`, `compose.ai.yaml`, `main_ai_postgres_v2.py`, `compose.ai.v2.yaml`).
- **What AI got right:** Clean `RETURNING id, title, done` queries with `%s` placeholders.
- **What AI missed:** Hardcoded `POSTGRES_PASSWORD: dev` in `compose.ai.yaml`, skipped `pg_isready` healthchecks, ran as `root`, and returned `422` on `{}` bodies (fixed in v2).

### A2 Persistence & DB Browser Screenshot
Executed SQL queries directly against SQLite `tasks.db` (see [`queries.sql`](queries.sql)):
![DB Browser tasks.db](db-browser.png)

### A1–A2 AI Rematch & Screenshots
- **A2 AI Rematch:** Fixed `422` -> `400`, `lifespan` DB init, and `/stats` in [`ai-version/main_ai_sqlite_v2.py`](ai-version/main_ai_sqlite_v2.py).
- **A1 AI Rematch:** Fixed `200` -> `204` on `DELETE`, `.strip()` validation, and integer IDs vs UUIDs.

![Swagger UI Endpoints](image.png)
![Swagger UI Schemas](image-1.png)
![Sample GET Output](image-2.png)
![Sample POST Output](image-3.png)
