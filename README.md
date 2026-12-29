# FlyRank Backend Track - Task Management API (Week 2 A1 & Week 3 A2)

A lightweight RESTful CRUD API built with **Python 3**, **FastAPI**, and **SQLite (`sqlite3`)** where tasks persist across server restarts in `tasks.db`.

---

## Quickstart Guide

### 1. Requirements & Installation
* Python 3.10+ installed

```bash
# Clone repository
git clone https://github.com/aryanbrahmane/todo-api.git
cd todo-api

# Setup virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

### 2. Run Application (One Command)
```bash
uvicorn main:app --reload
```
- **Server URL:** `http://localhost:8000`
- **Swagger UI Interactive Docs:** `http://localhost:8000/docs`
- **Database File:** `tasks.db` is created and seeded automatically with 3 example tasks on first startup (no manual DB setup required).

### 3. Run Automated API & Persistence Tests
```bash
python test_api.py
```

---

## Why SQLite? & Where Data Lives

- **Why SQLite:** SQLite is serverless, zero-configuration, and built directly into Python's standard library (`sqlite3`). It stores the entire database in a single local file on disk, letting data survive server restarts with zero external database setup (whereas high-concurrency multi-server production workloads would move to PostgreSQL).
- **Where the database lives:** `./tasks.db` in the project root (overridable via the `TASKS_DB_PATH` environment variable for isolated testing). It is listed in `.gitignore` so every fresh clone starts cleanly and auto-generates its own `tasks.db`.

---

## Endpoints Summary

| Method | Endpoint | Description | Status Codes |
| :--- | :--- | :--- | :--- |
| `GET` | `/` | API Metadata | `200` |
| `GET` | `/health` | Server Health Status | `200` |
| `GET` | `/stats` | Task Counts (`total`, `done`, `open`) via SQL `COUNT(*)` | `200` |
| `POST` | `/reset` | Restore Initial 3 Seeded Tasks (Transactional) | `200` |
| `GET` | `/tasks` | List Tasks (`?done=true`, `?search=term`, `?sort=title`) | `200`, `400` |
| `GET` | `/tasks/{id}` | Get Task Details | `200`, `404` |
| `POST` | `/tasks` | Create New Task | `201`, `400` |
| `PUT` | `/tasks/{id}` | Update Task (`title`, `done`) | `200`, `400`, `404` |
| `DELETE` | `/tasks/{id}` | Delete Task | `204`, `404` |

### Sample Request & Response (`curl -i`)
```bash
curl -i -X POST http://localhost:8000/tasks \
  -H "Content-Type: application/json" \
  -d '{"title":"Complete Week 3 Assignment"}'
```

```http
HTTP/1.1 201 Created
content-type: application/json

{"id":4,"title":"Complete Week 3 Assignment","done":false,"created_at":"2026-12-29T11:10:00Z","updated_at":"2026-12-29T11:10:00Z"}
```

---

## Persistence & SQL Exploration (Week 3 A2)

### Stage 4 Example SQL Query
Executed directly against `tasks.db` (see [queries.sql](queries.sql)):
```sql
SELECT * FROM tasks WHERE done = 1;
```
**What it returned:** It returned `[(2, 'Complete Backend Assignment', 1)]`, showing only the completed task row directly from disk—and running `UPDATE tasks SET done = 1;` followed by `GET /tasks` reflected the change immediately without restarting the server because both read the same `tasks.db` file.

### DB Browser for SQLite Screenshot
> **Action required before final submission:** Open `tasks.db` in **DB Browser for SQLite**, take a screenshot of the `tasks` table rows, save it as `db-browser.png` in the repo root, and replace the placeholder below:
>
> `![DB Browser tasks.db](db-browser.png)`

---

## Optional Extras & Engineering Notes

- **API Equivalence Proof (`test_api.py`):** Keeping the same endpoints, status codes (`200`, `201`, `204`, `400`, `404`), and payloads passing against SQLite proves that storage is just an implementation detail—clients cannot tell whether tasks live in a Python list or in `tasks.db`.
- **Indexes (`idx_tasks_done`, `idx_tasks_title`):** Database indexes let SQLite locate matching rows directly by `done` status or `title` instead of scanning every row in the table on each filtered or sorted query.
- **Transactions:** Wrapping multi-step seed and reset operations in a SQLite transaction guarantees all-or-nothing atomicity so a failure mid-operation never leaves the `tasks` table half-populated.
- **Timestamps & Schema Evolution (`created_at`, `updated_at`):** Adding `created_at` and `updated_at` after `tasks.db` already existed meant `CREATE TABLE IF NOT EXISTS` alone wouldn't update old databases, requiring `PRAGMA table_info(tasks)` checks, `ALTER TABLE` statements, and row backfills. Experiencing that friction firsthand is why formal schema migrations exist.

---

## Week 2 A1 Observations & AI Rematch

### Mortality Experiment Observation (A1)
**What happened when restarting the server in A1?**
All created and modified tasks disappeared, reverting back to the initial 3 pre-filled items because data lived strictly in volatile RAM. Moving storage to SQLite (`tasks.db`) in A2 solved this so tasks now survive restarts.

### A2 AI Rematch (AI vs Me — SQLite Migration)
Quarantined AI implementations live in [`ai-version/main_ai_sqlite.py`](ai-version/main_ai_sqlite.py) (v1) and [`ai-version/main_ai_sqlite_v2.py`](ai-version/main_ai_sqlite_v2.py) (v2), while the hand-built submission in [`main.py`](main.py) and [`database.py`](database.py) remains untouched.

- **Initial Prompt Used (v1):**
  > "Migrate my FastAPI in-memory task CRUD API to Python sqlite3 using tasks.db. Create a tasks table (id, title, done) if missing, seed 3 example tasks only when the table is empty, keep GET /tasks, GET /tasks/{id}, POST /tasks, PUT /tasks/{id}, and DELETE /tasks/{id} working with parameterized SQL queries, and return 400 on empty title and 404 when a task ID is not found."
- **Concrete Findings (`git diff --no-index database.py ai-version/main_ai_sqlite.py` & live checks):**
  1. **What AI did better:** Kept v1 concise in a single file with clean parameterized `?` placeholders on every SQL query and proper boolean conversion (`bool(r["done"])`).
  2. **What AI got wrong or quietly ignored:** Sending `{}` to `POST /tasks` returned `422` instead of `400` (default Pydantic behavior without a `RequestValidationError` handler), sending `{}` to `PUT /tasks/1` returned `200` instead of `400`, and `setup_db()` ran at import time with manual `conn.close()` calls that leak connections if an exception is raised before `close()`.
  3. **What the prompt forgot to specify (and AI silently decided):** The prompt didn't name A1's `/stats`, `/reset`, `?done=`, `?search=` filters, or `lifespan` startup, so the AI omitted `/stats` (`404 Not Found`) and query filtering completely and put routes + storage together in one file instead of separating [`database.py`](database.py).
- **Rematch (v2):** After updating the prompt to specify FastAPI `lifespan`, context-managed connection closing/rollback, a `RequestValidationError` -> `400` handler, `/stats`, and `?done=`/`?search=` filters, v2 returned `400` on invalid bodies (`POST {}`, `PUT {}`) and `200` on `GET /stats` cleanly.

### A1 AI Rematch (In-Memory)
- **Prompt Used:**
  > "Write a single-file Python FastAPI server implementing a task CRUD API on an in-memory list. The API must have: GET / returning API name/version, GET /health returning status ok, GET /tasks listing all tasks with optional query params done (bool) and search (str), GET /tasks/{id} returning 404 with JSON if missing, POST /tasks taking {title: str}, validating non-empty string, returning status 201 with created task, PUT /tasks/{id} updating title or done, DELETE /tasks/{id} returning status 204. Use proper HTTP status codes throughout. Include auto-generated Swagger UI."
- **Findings:**
  - **What AI did better:** Structured Pydantic response models neatly to automatically filter internal dictionary attributes.
  - **What AI missed / got wrong:** Used `200 OK` for deletion instead of `204 No Content`, and failed to strip whitespace on empty titles (`"   "` passed validation).
  - **Prompt Omissions:** Failed to specify integer auto-incrementing IDs vs UUIDs; the AI defaulted to string UUIDs.

### Week 2 Swagger UI & Working Screenshots
![Swagger UI Endpoints](image.png)
![Swagger UI Schemas](image-1.png)
![Sample GET Output](image-2.png)
![Sample POST Output](image-3.png)
