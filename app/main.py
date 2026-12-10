from fastapi import FastAPI


app = FastAPI(
    title="Task Manager API",
    version="0.1.0",
    description="Backend foundation for a task-management application.",
)


@app.get("/health", tags=["health"])
def health_check() -> dict[str, str]:
    """Return a simple response to confirm that the API is running."""
    return {"status": "ok"}
