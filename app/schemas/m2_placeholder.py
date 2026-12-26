"""TEMPORARY stand-in until M4 pushes app/schemas/models.py."""
from typing import Literal

from pydantic import BaseModel, Field

Access = Literal["ok", "blocked", "login_required", "not_found",
                 "timeout", "unsupported", "error"]


class Section(BaseModel):
    id: str
    heading: str
    level: int
    text: str
    hidden_text: list[str] = Field(default_factory=list)  # untrusted


class Page(BaseModel):
    url: str
    title: str = ""
    access: Access
    rendered: bool = False
    updated: str | None = None  # ISO 8601 date or date-time
    version: str | None = None
    sections: list[Section] = Field(default_factory=list)
    error: str | None = None
    retrieved_at: str


class Evidence(BaseModel):
    url: str
    section_id: str
    heading: str
    quote: str
    score: float
