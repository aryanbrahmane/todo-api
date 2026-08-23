from fastapi import FastAPI, HTTPException, status

app = FastAPI(title="Task API", version="1.0")

# In-memory database
INITIAL_TASKS = [
    {"id": 1, "title": "Buy groceries", "done": False},
    {"id": 2, "title": "Complete Backend Assignment", "done": True},
    {"id": 3, "title": "Electricity bill", "done": False},
]

tasks_db = [task.copy() for task in INITIAL_TASKS]

@app.get("/", summary="Root endpoint")
def get_root():
    return {"name": "Task API", "version": "1.0", "endpoints": ["/tasks"]}

@app.get("/health", summary="Health check endpoint")
def get_health():
    return {"status": "ok"}

@app.get("/tasks", summary="List all tasks")
def get_tasks():
    return tasks_db

@app.get("/tasks/{task_id}", summary="Get a single task by ID")
def get_task(task_id: int):
    for task in tasks_db:
        if task["id"] == task_id:
            return task
    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail=f"Task {task_id} not found"
    )