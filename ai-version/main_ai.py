"""
AI-Generated Version
Prompt: Write a single-file Python FastAPI server implementing a task CRUD API on an in-memory list...
"""
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from typing import Optional, List
import uuid

app = FastAPI(title="Task API", version="1.0")

tasks = []

class TaskCreate(BaseModel):
    title: str

class TaskUpdate(BaseModel):
    title: Optional[str] = None
    done: Optional[bool] = None

class Task(BaseModel):
    id: str
    title: str
    done: bool

@app.get("/")
def read_root():
    return {"name": "Task API", "version": "1.0", "endpoints": ["/tasks"]}

@app.get("/health")
def health_check():
    return {"status": "ok"}

@app.get("/tasks", response_model=List[Task])
def get_tasks(done: Optional[bool] = None, search: Optional[str] = None):
    result = tasks
    if done is not None:
        result = [t for t in result if t["done"] == done]
    if search:
        result = [t for t in result if search.lower() in t["title"].lower()]
    return result

@app.get("/tasks/{task_id}", response_model=Task)
def get_task(task_id: str):
    for task in tasks:
        if task["id"] == task_id:
            return task
    raise HTTPException(status_code=404, detail="Task not found")

@app.post("/tasks", status_code=201, response_model=Task)
def create_task(task_in: TaskCreate):
    if not task_in.title:
        raise HTTPException(status_code=400, detail="Title cannot be empty")
    
    new_task = {
        "id": str(uuid.uuid4()), 
        "title": task_in.title,
        "done": False
    }
    tasks.append(new_task)
    return new_task

@app.put("/tasks/{task_id}", response_model=Task)
def update_task(task_id: str, task_in: TaskUpdate):
    for task in tasks:
        if task["id"] == task_id:
            if task_in.title is not None:
                if not task_in.title:
                    raise HTTPException(status_code=400, detail="Title cannot be empty")
                task["title"] = task_in.title
            if task_in.done is not None:
                task["done"] = task_in.done
            return task
    raise HTTPException(status_code=404, detail="Task not found")

@app.delete("/tasks/{task_id}")
def delete_task(task_id: str):
    for i, task in enumerate(tasks):
        if task["id"] == task_id:
            del tasks[i]
            return {"message": "Task deleted"} 
            
    raise HTTPException(status_code=404, detail="Task not found")