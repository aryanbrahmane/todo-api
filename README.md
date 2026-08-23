# FlyRank Backend Track - Week 2 Assignment A1: CRUD Task API

A fast, lightweight, lightweight in-memory RESTful CRUD API built using Python 3 and FastAPI.

---

## Quickstart Guide

### 1. Requirements & Installation
* Python 3.10+ installed

```bash
# Clone repository
git clone <your-github-repo-link>
cd todo-api

# Setup virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

### 2. Run Application
```bash
uvicorn main:app --reload
Server runs at: http://localhost:8000Swagger UI Interactive Docs: http://localhost:8000/docsEndpoints SummaryMethodEndpointDescriptionStatus CodesGET/API Metadata200GET/healthServer Health Status200GET/statsTask Counts (Total, Open, Completed)200POST/resetRestore Initial Dataset200GET/tasksList Tasks (Supports ?done=true & ?search=term)200GET/tasks/{id}Get Task Details200, 404POST/tasksCreate New Task201, 400PUT/tasks/{id}Update Task (title, done)200, 400, 404DELETE/tasks/{id}Delete Task204, 404Sample Request & Response (curl -i)Bash$ curl -i -X POST http://localhost:8000/tasks \
  -H "Content-Type: application/json" \
  -d '{"title":"Complete Week 2 Assignment"}'

HTTP/1.1 201 Created
date: Sun, 23 Aug 2026 18:30:00 GMT
server: uvicorn
content-length: 62
content-type: application/json

{"id":4,"title":"Complete Week 2 Assignment","done":false}
Mortality Experiment Observation
What happened when restarting the server?
All created and modified tasks disappeared, reverting back to the initial 3 pre-filled items.Why?Data is held strictly in volatile RAM memory (Python process list variable). When the process terminates, all runtime memory allocations are wiped clean; persistent storage engines (like SQL/NoSQL databases) are necessary to survive application restarts.

AI Rematch (AI vs Me) Analysis
Prompt Used
"Write a single-file Python FastAPI server implementing a task CRUD API on an in-memory list. The API must have: GET / returning API name/version, GET /health returning status ok, GET /tasks listing all tasks with optional query params done (bool) and search (str), GET /tasks/{id} returning 404 with JSON if missing, POST /tasks taking {title: str}, validating non-empty string, returning status 201 with created task, PUT /tasks/{id} updating title or done, DELETE /tasks/{id} returning status 204. Use proper HTTP status codes throughout. Include auto-generated Swagger UI."
Differences & Code Review Findings
What AI did better: The AI structured Pydantic response models neatly to automatically filter out internal dictionary attributes.
What AI missed / got wrong: The AI used 200 OK for deletion instead of 204 No Content and returned an empty string, violating standard REST principles. It also failed to handle trailing/leading whitespace validation on empty string titles ("   " passed validation).
Prompt Omissions: The original prompt failed to specify whether to use auto-incrementing integer IDs or UUIDs; the AI defaulted to string UUIDs, whereas standard numeric IDs fit simple task management better.

Swagger UI Screenshot:
![alt text](image.png)
![alt text](image-1.png)

Example working:
![alt text](image-2.png)
![alt text](image-3.png)