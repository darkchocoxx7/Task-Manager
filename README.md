# Task Manager API

Backend learning project built incrementally with Python and FastAPI.

## Run the API

Create and activate a virtual environment, install the dependencies, then start FastAPI:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
uvicorn app.main:app --reload
```

The health endpoint is available at http://127.0.0.1:8000/health.
