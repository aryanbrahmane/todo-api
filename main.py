from fastapi import FastAPI

app = FastAPI(title="Task API", version="1.0")

@app.get("/", summary="Root endpoint returning API metadata")
def get_root():
    return {
        "name": "Task API",
        "version": "1.0",
        "endpoints": ["/tasks", "/health", "/stats"]
    }

@app.get("/health", summary="Health check endpoint")
def get_health():
    return {"status": "ok"}