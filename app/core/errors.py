from typing import Any


class ApiError(Exception):
    """Small structured error used for expected API failures."""

    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        fields: list[dict[str, Any]] | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.fields = fields
        self.headers = headers


class ResourceNotFoundError(ApiError):
    def __init__(self, resource: str) -> None:
        super().__init__(404, f"{resource.upper()}_NOT_FOUND", f"{resource.capitalize()} was not found.")


class ResourceConflictError(ApiError):
    def __init__(self, message: str = "The requested resource conflicts with existing data.") -> None:
        super().__init__(409, "RESOURCE_CONFLICT", message)
