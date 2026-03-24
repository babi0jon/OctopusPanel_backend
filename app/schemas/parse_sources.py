from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ParseSourceOut(BaseModel):
    platform: str
    notes: str
    link: str
    markup: float
    enabled: bool

    model_config = ConfigDict(from_attributes=True)


class ParseSourceCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    notes: str = ""
    link: str = Field(..., min_length=1)
    markup: float
    enabled: bool = True

    @field_validator("notes", "link", mode="before")
    @classmethod
    def _strip_text(cls, value: object) -> str:
        return str(value or "").strip()


class ParseSourceUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    current_link: str = Field(..., min_length=1)
    link: str | None = None
    notes: str | None = None
    markup: float | None = None
    enabled: bool | None = None

    @field_validator("current_link", "link", "notes", mode="before")
    @classmethod
    def _strip_optional_text(cls, value: object) -> str | None:
        if value is None:
            return None
        return str(value).strip()


class ParseSourceDelete(BaseModel):
    model_config = ConfigDict(extra="forbid")

    link: str = Field(..., min_length=1)

    @field_validator("link", mode="before")
    @classmethod
    def _strip_link(cls, value: object) -> str:
        return str(value or "").strip()


class ParseSourceImportRow(BaseModel):
    link: str
    markup: float
    notes: str = ""


class ParseSourceImportOut(BaseModel):
    imported: int
