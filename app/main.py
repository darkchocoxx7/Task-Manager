import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError, OperationalError, SQLAlchemyError
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.api.auth import router as auth_router
from app.api.health import router as health_router
from app.api.projects import router as projects_router
from app.api.tasks import router as tasks_router
from app.api.workspace import router as workspace_router
from app.core.config import get_authentication_settings, get_settings
from app.core.errors import ApiError
from app.db.session import DatabaseUnavailableError
from app.schemas.workspace import MAX_IMPORT_BODY_BYTES


logger = logging.getLogger(__name__)
_PRIVATE_API_PREFIXES = (
    "/api/v1/auth/",
    "/api/v1/projects",
    "/api/v1/tasks/",
    "/api/v1/workspace/",
)


def _private_api_path(request: Request) -> bool:
    return request.url.path.startswith(_PRIVATE_API_PREFIXES)


@asynccontextmanager
async def _lifespan(_app: FastAPI):
    """Fail closed before serving protected workspace routes."""

    get_authentication_settings()
    yield


class _ImportPayloadTooLarge(Exception):
    pass


class ImportBodyLimitMiddleware:
    """Reject oversized import bodies before FastAPI parses JSON."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    @staticmethod
    async def _send_payload_limit_response(scope: Scope, receive: Receive, send: Send) -> None:
        response = JSONResponse(
            status_code=413,
            content={
                "detail": {
                    "code": "PAYLOAD_TOO_LARGE",
                    "message": "Workspace import payload is too large.",
                }
            },
        )
        await response(scope, receive, send)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope.get("type") != "http" or scope.get("path") != "/api/v1/workspace/import":
            await self.app(scope, receive, send)
            return

        headers = dict(scope.get("headers", []))
        content_length = headers.get(b"content-length")
        if content_length is not None:
            try:
                if int(content_length) > MAX_IMPORT_BODY_BYTES:
                    await self._send_payload_limit_response(scope, receive, send)
                    return
            except ValueError:
                pass

        received_bytes = 0

        async def limited_receive() -> Message:
            nonlocal received_bytes
            message = await receive()
            if message.get("type") == "http.request":
                received_bytes += len(message.get("body", b""))
                if received_bytes > MAX_IMPORT_BODY_BYTES:
                    raise _ImportPayloadTooLarge
            return message

        try:
            await self.app(scope, limited_receive, send)
        except _ImportPayloadTooLarge:
            await self._send_payload_limit_response(scope, receive, send)


app = FastAPI(
    title="Task Manager API",
    version="0.3.0",
    description="Local development API for PostgreSQL-backed task management.",
    lifespan=_lifespan,
)

app.add_middleware(
    ImportBodyLimitMiddleware,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().trusted_frontend_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Accept", "Content-Type", "Origin", "X-CSRF-Token"],
)


@app.exception_handler(DatabaseUnavailableError)
def database_unavailable_handler(
    _request: Request,
    _exc: DatabaseUnavailableError,
) -> JSONResponse:
    headers = {"Cache-Control": "no-store"} if _private_api_path(_request) else None
    return JSONResponse(
        status_code=503,
        content={
            "detail": {
                "code": "DATABASE_UNAVAILABLE",
                "message": "Database is unavailable.",
            }
        },
        headers=headers,
    )


@app.exception_handler(ApiError)
def api_error_handler(_request: Request, exc: ApiError) -> JSONResponse:
    detail: dict[str, object] = {
        "code": exc.code,
        "message": exc.message,
    }
    if exc.fields:
        detail["fields"] = exc.fields
    headers = dict(exc.headers or {})
    if _private_api_path(_request):
        headers.setdefault("Cache-Control", "no-store")
    return JSONResponse(status_code=exc.status_code, content={"detail": detail}, headers=headers)


@app.exception_handler(RequestValidationError)
def request_validation_handler(_request: Request, exc: RequestValidationError) -> JSONResponse:
    fields = [
        {
            "field": ".".join(str(part) for part in error["loc"] if part != "body"),
            "code": error["type"],
            "message": error["msg"],
        }
        for error in exc.errors()
    ]
    headers = {"Cache-Control": "no-store"} if _private_api_path(_request) else None
    return JSONResponse(
        status_code=422,
        content={
            "detail": {
                "code": "VALIDATION_ERROR",
                "message": "Request validation failed.",
                "fields": fields,
            }
        },
        headers=headers,
    )


@app.exception_handler(IntegrityError)
def integrity_error_handler(_request: Request, _exc: IntegrityError) -> JSONResponse:
    headers = {"Cache-Control": "no-store"} if _private_api_path(_request) else None
    return JSONResponse(
        status_code=409,
        content={
            "detail": {
                "code": "RESOURCE_CONFLICT",
                "message": "The request conflicts with existing database constraints.",
            }
        },
        headers=headers,
    )


@app.exception_handler(OperationalError)
def operational_error_handler(_request: Request, _exc: OperationalError) -> JSONResponse:
    logger.warning("Database operation was unavailable.")
    headers = {"Cache-Control": "no-store"} if _private_api_path(_request) else None
    return JSONResponse(
        status_code=503,
        content={
            "detail": {
                "code": "DATABASE_UNAVAILABLE",
                "message": "Database is unavailable.",
            }
        },
        headers=headers,
    )


@app.exception_handler(SQLAlchemyError)
def sqlalchemy_error_handler(_request: Request, _exc: SQLAlchemyError) -> JSONResponse:
    logger.exception("Unhandled database error.")
    headers = {"Cache-Control": "no-store"} if _private_api_path(_request) else None
    return JSONResponse(
        status_code=500,
        content={
            "detail": {
                "code": "INTERNAL_ERROR",
                "message": "An internal server error occurred.",
            }
        },
        headers=headers,
    )


app.include_router(health_router)
app.include_router(auth_router)
app.include_router(projects_router)
app.include_router(tasks_router)
app.include_router(workspace_router)
