from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware


app = FastAPI(
    title="Task Manager API",
    version="0.1.0",
    description="Backend foundation for a task-management application.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=False,
    allow_methods=["GET"],
    allow_headers=["Accept", "Content-Type"],
)


@app.get("/health", tags=["health"])
def health_check() -> dict[str, str]:
    """Return a simple response to confirm that the API is running."""
    return {"status": "ok"}
