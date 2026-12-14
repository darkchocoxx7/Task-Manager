from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.values import ProjectStatus


def _trim_text(value: object) -> object:
    if value is None:
        raise ValueError("This field cannot be null.")
    return value.strip() if isinstance(value, str) else value


class ProjectCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=2, max_length=200)
    description: str = Field(min_length=10, max_length=5000)
    status: ProjectStatus

    _trim_name = field_validator("name", mode="before")(_trim_text)
    _trim_description = field_validator("description", mode="before")(_trim_text)


class ProjectUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=2, max_length=200)
    description: str | None = Field(default=None, min_length=10, max_length=5000)
    status: ProjectStatus | None = None

    _trim_name = field_validator("name", mode="before")(_trim_text)
    _trim_description = field_validator("description", mode="before")(_trim_text)

    @field_validator("status", mode="before")
    @classmethod
    def reject_null_status(cls, value: object) -> object:
        if value is None:
            raise ValueError("This field cannot be null.")
        return value


class ProjectResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    name: str
    description: str
    status: ProjectStatus
    progress: int = Field(ge=0, le=100)
    sort_order: int
    created_at: datetime
    updated_at: datetime
