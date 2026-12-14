from __future__ import annotations

import math
import re
from datetime import date
from enum import Enum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


MAX_IMPORT_PROJECTS = 500
MAX_IMPORT_TASKS = 5000
MAX_IMPORT_NAME_LENGTH = 200
MAX_IMPORT_TEXT_LENGTH = 5000
MAX_IMPORT_BODY_BYTES = 2 * 1024 * 1024
SAFE_IDENTIFIER_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,254}$")


class LegacyProjectStatus(str, Enum):
    ON_TRACK = "On track"
    AT_RISK = "At risk"
    PLANNING = "Planning"


class LegacyTaskStatus(str, Enum):
    IN_PROGRESS = "In progress"
    TODO = "Todo"
    COMPLETED = "Completed"


class LegacyTaskPriority(str, Enum):
    HIGH = "High"
    MEDIUM = "Medium"
    LOW = "Low"


def _validate_identifier(value: object) -> object:
    if not isinstance(value, str) or not SAFE_IDENTIFIER_PATTERN.fullmatch(value):
        raise ValueError("Identifier must use a route-safe legacy ID format and be 1-255 characters.")
    return value


def _validate_required_text(value: object) -> object:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("This field must be a non-empty string.")
    if len(value) > MAX_IMPORT_TEXT_LENGTH:
        raise ValueError(f"This field must be at most {MAX_IMPORT_TEXT_LENGTH} characters.")
    return value


def _validate_description(value: object) -> object:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Description must be a non-empty string.")
    if len(value) > MAX_IMPORT_TEXT_LENGTH:
        raise ValueError(f"Description must be at most {MAX_IMPORT_TEXT_LENGTH} characters.")
    return value


def _validate_progress(value: object) -> object:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError("Progress must be a finite number from 0 to 100.")
    if not 0 <= value <= 100:
        raise ValueError("Progress must be a number from 0 to 100.")
    return value


def _parse_legacy_date(value: object) -> date:
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        raise ValueError("dueDate must use YYYY-MM-DD format.")
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError("dueDate must be a valid calendar date.") from exc


class LegacyProject(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: Annotated[str, Field(min_length=1, max_length=255)]
    name: Annotated[str, Field(max_length=MAX_IMPORT_NAME_LENGTH)]
    description: Annotated[str, Field(max_length=MAX_IMPORT_TEXT_LENGTH)]
    progress: float
    status: LegacyProjectStatus

    _validate_id = field_validator("id", mode="before")(_validate_identifier)
    _validate_name = field_validator("name", mode="before")(_validate_required_text)
    _validate_description = field_validator("description", mode="before")(_validate_description)
    _validate_progress_value = field_validator("progress", mode="before")(_validate_progress)


class LegacyTask(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: Annotated[str, Field(min_length=1, max_length=255)]
    title: Annotated[str, Field(max_length=MAX_IMPORT_NAME_LENGTH)]
    description: Annotated[str, Field(max_length=MAX_IMPORT_TEXT_LENGTH)]
    projectId: Annotated[str, Field(min_length=1, max_length=255)]
    projectName: Annotated[str, Field(max_length=MAX_IMPORT_NAME_LENGTH)]
    priority: LegacyTaskPriority
    status: LegacyTaskStatus
    dueDate: date

    _validate_id = field_validator("id", mode="before")(_validate_identifier)
    _validate_project_id = field_validator("projectId", mode="before")(_validate_identifier)
    _validate_title = field_validator("title", mode="before")(_validate_required_text)
    _validate_description = field_validator("description", mode="before")(_validate_description)
    _validate_project_name = field_validator("projectName", mode="before")(_validate_required_text)
    _parse_due_date = field_validator("dueDate", mode="before")(_parse_legacy_date)


class WorkspaceImportRequest(BaseModel):
    """The exact V2 LocalStorage workspace shape accepted by the import API."""

    model_config = ConfigDict(extra="forbid")

    projects: Annotated[list[LegacyProject], Field(max_length=MAX_IMPORT_PROJECTS)]
    tasks: Annotated[list[LegacyTask], Field(max_length=MAX_IMPORT_TASKS)]


class WorkspaceImportResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    result: Literal["imported", "already_imported"]
    project_count: int = Field(ge=0)
    task_count: int = Field(ge=0)
