import re
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.values import TaskPriority, TaskStatus


def _trim_text(value: object) -> object:
    if value is None:
        raise ValueError("This field cannot be null.")
    return value.strip() if isinstance(value, str) else value


def _parse_calendar_date(value: object) -> date:
    if value is None:
        raise ValueError("This field cannot be null.")
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        raise ValueError("due_date must use YYYY-MM-DD format.")
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError("due_date must be a valid calendar date.") from exc


class TaskCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=2, max_length=200)
    description: str = Field(min_length=5, max_length=5000)
    status: TaskStatus
    priority: TaskPriority
    due_date: date

    _trim_title = field_validator("title", mode="before")(_trim_text)
    _trim_description = field_validator("description", mode="before")(_trim_text)
    _parse_due_date = field_validator("due_date", mode="before")(_parse_calendar_date)


class TaskUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=2, max_length=200)
    description: str | None = Field(default=None, min_length=5, max_length=5000)
    status: TaskStatus | None = None
    priority: TaskPriority | None = None
    due_date: date | None = None

    _trim_title = field_validator("title", mode="before")(_trim_text)
    _trim_description = field_validator("description", mode="before")(_trim_text)
    _parse_due_date = field_validator("due_date", mode="before")(_parse_calendar_date)

    @field_validator("status", "priority", mode="before")
    @classmethod
    def reject_null_enum(cls, value: object) -> object:
        if value is None:
            raise ValueError("This field cannot be null.")
        return value


class TaskResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    project_id: str
    project_name: str
    title: str
    description: str
    status: TaskStatus
    priority: TaskPriority
    due_date: date
    sort_order: int
    created_at: datetime
    updated_at: datetime
