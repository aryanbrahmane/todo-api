# FlyRank Backend Track - Task Management API (A1 -> A2 -> A3)

A containerized RESTful CRUD API built with **Python 3**, **FastAPI**, **PostgreSQL**, and **Docker Compose**.
This repository tracks the three storage swaps across the FlyRank Backend Track:
- **A1:** In-memory Python list (volatile on restart)
- **A2:** Local SQLite file (`tasks.db`)
- **A3 (Current):** Containerized PostgreSQL server (`db` service) + containerized FastAPI (`api` service) started together with one command.

---

## Quickstart Guide (One Command with Docker Compose)

### 1. Requirements
- [Docker Desktop](https://www.docker.com/products/docker-desktop/) (or Podman + Compose) installed and running

### 2. Configure Secrets & Run the Whole Stack
```bash
# 1. Clone repository
git clone https://github.com/aryanbrahmane/todo-api.git
cd todo-api

# 2. Create your local .env from the committed template (never commit .env!)
cp .env.example .env

# 3. Start PostgreSQL + FastAPI together
docker compose up --build
```
- **API URL:** `http://localhost:8000`
- **Swagger UI Interactive Docs:** `http://localhost:8000/docs`
- **PostgreSQL:** `localhost:5432` (persisted via Docker named volume `taskdata:/var/lib/postgresql/data`)
- **Automatic Setup:** On startup, the API creates the `tasks` table (with `idx_tasks_done` and `idx_tasks_title` indexes) and seeds 3 initial tasks once if empty.

### 3. Environment Variables (`.env.example`)
See [`.env.example`](.env.example) for required variables (`.env` is git-ignored so secrets are never committed):

| Variable | Purpose | Example |
| :--- | :--- | :--- |
| `POSTGRES_USER` | PostgreSQL username for the `db` container | `postgres` |
| `POSTGRES_PASSWORD` | PostgreSQL password (keep secret in `.env`) | `changeme` |
| `POSTGRES_DB` | Database name created on first boot | `tasks` |
| `DATABASE_URL` | Connection string used when running API locally against container DB | `postgresql://postgres:changeme@localhost:5432/tasks` |

### 4. Local Development Without Containerizing API (Optional)
```bash
# Start only PostgreSQL in Docker
docker run --name taskdb -e POSTGRES_PASSWORD=dev -e POSTGRES_DB=tasks \
  -p 5432:5432 -v taskdata:/var/lib/postgresql/data -d postgres:16-alpine

# Create & activate virtual environment, install deps, and run FastAPI locally
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
pip install -r requirements.txt
uvicorn main:app --reload
```

### 5. Run Automated Tests
```bash
python test_api.py
```
- Runs contract tests (SQL parameterization, validation, health check) offline and automatically runs full live CRUD integration tests when the Docker stack or PostgreSQL is running.

---

## Endpoints Summary

| Method | Endpoint | Description | Status Codes |
| :--- | :--- | :--- | :--- |
| `GET` | `/` | API Metadata | `200` |
| `GET` | `/health` | App + PostgreSQL `SELECT 1` Health Check | `200`, `503` |
| `GET` | `/stats` | Task Counts (`total`, `done`, `open`) via SQL `COUNT(*)` | `200` |
| `POST` | `/reset` | Restore Initial 3 Seeded Tasks (`TRUNCATE ... RESTART IDENTITY`) | `200` |
| `GET` | `/tasks` | List Tasks (`?done=true`, `?search=term`, `?sort=title`) | `200`, `400` |
| `GET` | `/tasks/{id}` | Get Task Details | `200`, `404` |
| `POST` | `/tasks` | Create New Task | `201`, `400` |
| `PUT` | `/tasks/{id}` | Update Task (`title`, `done`) | `200`, `400`, `404` |
| `DELETE` | `/tasks/{id}` | Delete Task | `204`, `404` |

### Sample Request & Response (`curl -i`)
```bash
curl -i -X POST http://localhost:8000/tasks \
  -H "Content-Type: application/json" \
  -d '{"title":"Containerize task API"}'
```

```http
HTTP/1.1 201 Created
content-type: application/json

{"id":4,"title":"Containerize task API","done":false,"created_at":"2026-12-30T11:15:00Z","updated_at":"2026-12-30T11:15:00Z"}
```

---

## PostgreSQL & Persistence Verification (A3)

### Inspecting Postgres Inside the Container
```bash
docker compose exec db psql -U postgres -d tasks -c "\dt" -c "SELECT * FROM tasks;"
```

### PostgreSQL Database Screenshot
> **Action required after running `docker compose up`:** Capture a screenshot of `psql` (`\dt` + `SELECT * FROM tasks;`) or pgAdmin/DBeaver connected to `localhost:5432/tasks`, save it as `postgres-db.png` in the repo root, and replace this placeholder:
>
> `![PostgreSQL tasks table](postgres-db.png)`

---

## Engineering Notes & Stretch Reflections (A3)

- **Same API Across Three Storage Engines:** Keeping the exact same endpoints, status codes (`200`, `201`, `204`, `400`, `404`), and response shapes across in-memory Python lists (A1), SQLite (A2), and PostgreSQL (A3) proves that storage is just an implementation detail—only [`database.py`](database.py) changed while route handlers in [`main.py`](main.py) remained stable (which A15 Layered Architecture formalizes cleanly).
- **Database Health Check (`GET /health`):** Runs `SELECT 1` against PostgreSQL and returns `200 {"status": "ok", "db": "ok"}` or `503`. A load balancer polls this endpoint and automatically stops routing user traffic to an API instance whose database connection is down.
- **Why Volumes Exist:** Without a named volume (`taskdata:/var/lib/postgresql/data`), deleting or recreating the `db` container wipes PostgreSQL's writable container layer and loses every row; mounting a volume stores database files outside the container lifecycle so data survives `docker compose down` and `up`.
- **Multi-stage [`Dockerfile`](Dockerfile):** Uses a `python:3.12-slim` builder stage to install dependencies into `/opt/venv` and copies only `/opt/venv` plus [`main.py`](main.py) and [`database.py`](database.py) into a non-root runtime stage.

---

## A3 AI Rematch (AI vs Me — Containerized PostgreSQL)

Quarantined AI-generated stack files live in [`ai-version/`](ai-version/) (`main_ai_postgres.py`, `Dockerfile.ai`, `compose.ai.yaml`, and v2 rematch `main_ai_postgres_v2.py` + `compose.ai.v2.yaml`), while the hand-built stack ([`main.py`](main.py), [`database.py`](database.py), [`Dockerfile`](Dockerfile), [`compose.yaml`](compose.yaml)) stays untouched.

- **Initial Prompt Used (v1):**
  > "Containerize my FastAPI task CRUD API with PostgreSQL using psycopg and Docker Compose. Read DATABASE_URL from .env, create the tasks table (id, title, done) if missing, seed 3 tasks only if the table is empty, implement GET /tasks, GET /tasks/{id}, POST /tasks, PUT /tasks/{id}, and DELETE /tasks/{id} using parameterized queries, return 400 on empty title and 404 on unknown id, and store Postgres data in a named volume."
- **Concrete Findings (`git diff --no-index` against [`compose.yaml`](compose.yaml), [`Dockerfile`](Dockerfile), and [`database.py`](database.py)):**
  1. **What AI did better:** Kept `ai-version/main_ai_postgres.py` compact (~105 lines) with `RETURNING id, title, done` on inserts/updates and parameterized `%s` queries throughout.
  2. **What AI got wrong or quietly ignored:** `ai-version/compose.ai.yaml` hardcoded `POSTGRES_PASSWORD: dev` and `DATABASE_URL` instead of reading from `.env`, used `depends_on: [db]` without a `pg_isready` healthcheck (causing `init_db()` at import time to crash when Postgres boots slowly), and `ai-version/Dockerfile.ai` ran as `root` in a single-stage image.
  3. **What the prompt forgot to specify (and AI silently decided):** The prompt didn't specify FastAPI `lifespan`, `RequestValidationError` -> `400` handling, `/health` (`SELECT 1`), `/stats`, `?done=`/`?search=` filters, or separating storage into [`database.py`](database.py), so AI returned `422` on `{}` payloads and omitted `/health`, `/stats`, and query filtering.
- **Rematch (v2):** Updating the prompt to specify `.env` variable interpolation, `pg_isready` `service_healthy` dependency, `lifespan` + retry loop, `RequestValidationError` -> `400`, `/health` `SELECT 1`, and `/stats` produced [`ai-version/compose.ai.v2.yaml`](ai-version/compose.ai.v2.yaml) and [`ai-version/main_ai_postgres_v2.py`](ai-version/main_ai_postgres_v2.py) matching the hand-built stack's resilience.

---

## Previous Assignment History (A1 & A2)

### A2 Persistence & DB Browser Screenshot
Executed SQL queries directly against SQLite `tasks.db` (see [`queries.sql`](queries.sql)):
```sql
SELECT * FROM tasks WHERE done = 1;
```
![DB Browser tasks.db](db-browser.png)

### A1 Mortality Experiment Observation
In A1, restarting the server wiped created/updated tasks because data lived strictly in volatile RAM. Moving to SQLite (A2) and then containerized PostgreSQL with a Docker volume (A3) gives true persistence across restarts.

### A2 AI Rematch (AI vs Me — SQLite Migration)
Quarantined AI implementations live in [`ai-version/main_ai_sqlite.py`](ai-version/main_ai_sqlite.py) (v1) and [`ai-version/main_ai_sqlite_v2.py`](ai-version/main_ai_sqlite_v2.py) (v2).
- **What AI did better:** Clean parameterized `?` placeholders and `bool(r["done"])` conversion.
- **What AI missed:** `POST {}` returned `422` instead of `400`, `PUT {}` returned `200` instead of `400`, and `/stats` was omitted (`404`).
- **Rematch (v2):** Adding `lifespan`, context-managed connection rollback/close, `RequestValidationError` -> `400`, and `/stats` fixed all mismatches.

### A1 AI Rematch (In-Memory) & Screenshots
- **What AI missed:** Used `200 OK` on `DELETE` instead of `204 No Content`, skipped `.strip()` whitespace checks, and defaulted to UUID strings instead of integer IDs.

![Swagger UI Endpoints](image.png)
![Swagger UI Schemas](image-1.png)
![Sample GET Output](image-2.png)
![Sample POST Output](image-3.png)
