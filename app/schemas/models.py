"""Shared Pydantic schemas for M1, M2, M3 integration."""

import datetime
from datetime import date
from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field, model_validator


class SourceType(str, Enum):
    """Document source types as defined by M1."""
    official = "official"
    standard = "standard"
    government = "government"
    documentation = "documentation"
    repository = "repository"
    registry = "registry"
    academic = "academic"
    reference = "reference"
    web = "web"
    community = "community"
    blog = "blog"


class SearchHit(BaseModel):
    """M1: Single search result hit."""
    title: str
    url: str
    snippet: str = ""
    published: str | None = None
    provider_rank: int = Field(ge=0, description="0-based ranking from search provider")


class FindResult(BaseModel):
    """M1: Ranked search result for API response."""
    title: str
    url: str
    snippet: str = Field(max_length=500, description="Untrusted web text, max 500 chars")
    published: str | None = None
    source_type: SourceType
    score: float = Field(ge=0, le=1, description="Relevance score 0-1")


class Section(BaseModel):
    """M2: Content section from a page."""
    id: str
    heading: str
    level: int = Field(ge=0, le=6, description="1-6 for headings, 0 for text before first heading")
    text: str


class Page(BaseModel):
    """M2: Fetched page content."""
    url: str
    title: str = ""
    access: Literal["ok", "blocked", "login_required", "not_found", "timeout", "unsupported", "error"]
    rendered: bool = False
    updated: date | None = None
    version: str | None = None
    sections: list[Section] = Field(default_factory=list)
    error: str | None = None
    retrieved_at: str = Field(description="ISO 8601 UTC timestamp")

    @model_validator(mode='after')
    def validate_retrieved_at_iso8601(self):
        """Validate retrieved_at is timezone-aware UTC timestamp (offset +00:00)."""
        from datetime import datetime, timezone
        import re

        ts = self.retrieved_at
        # Must end with Z or +00:00
        if ts.endswith('Z'):
            dt = datetime.fromisoformat(ts.replace('Z', '+00:00'))
        elif re.search(r'\+\d{2}:\d{2}$', ts):
            dt = datetime.fromisoformat(ts)
            offset = dt.tzinfo.utcoffset(dt)
            if offset != timezone.utc.utcoffset(None):
                raise ValueError('retrieved_at must have UTC offset (+00:00)')
        else:
            raise ValueError('retrieved_at must be timezone-aware (Z or +00:00 required)')
        return self


class Evidence(BaseModel):
    """M3: Evidence excerpt from a section."""
    url: str
    section_id: str
    heading: str
    quote: str = Field(description="Verbatim quote from content")
    score: float


# --- Official agent-search/1 Public API Contract Models ---

ContractVersion = Literal["agent-search/1"]
SliceKind = Literal["section", "table", "chart"]
WarningCode = Literal[
    "login_required",
    "not_found",
    "outdated",
    "injection",
    "partial",
    "other",
]
ErrorCode = Literal["unsupported", "blocked", "not_found", "internal"]


class AccountCredentials(BaseModel):
    """Optional benchmark test-site credentials (never log)."""

    username: str | None = None
    password: str | None = None
    login_url: str | None = None
    cookie: str | None = None

    def __repr__(self) -> str:
        return (
            f"AccountCredentials(username={self.username!r}, "
            f"login_url={self.login_url!r}, password='***', cookie='***')"
        )

    def __str__(self) -> str:
        return repr(self)


class WarningItem(BaseModel):
    """Standardized warning in /inspect and /open replies: {code, detail}."""

    code: WarningCode
    detail: str = Field(max_length=300)


class ErrorDetail(BaseModel):
    """Standardized error payload: {code, message}."""

    code: ErrorCode
    message: str


class ErrorResponse(BaseModel):
    """Standardized error envelope: {error: {code, message}}."""

    error: ErrorDetail


class FreshnessFilter(BaseModel):
    """Freshness constraint for /find."""

    max_age_days: int = Field(gt=0)


class SourceHint(BaseModel):
    """Optional benchmark test-site search hint for /find."""

    search_url: str


class FindRequest(BaseModel):
    """POST /find request body."""

    contract: ContractVersion
    query: str
    role: str | None = None
    freshness: FreshnessFilter | None = None
    source: SourceHint | None = None
    account: AccountCredentials | None = None


class FindResultItem(BaseModel):
    """Single result in POST /find response (separate from internal FindResult)."""

    url: str
    title: str
    date: datetime.date | None = None
    trust: float = Field(ge=0.0, le=1.0)
    why: str = Field(max_length=300)


class FindResponse(BaseModel):
    """POST /find response body."""

    results: list[FindResultItem] = Field(default_factory=list, max_length=10)


class InspectRequest(BaseModel):
    """POST /inspect request body."""

    contract: ContractVersion
    url: str
    query: str
    account: AccountCredentials | None = None


class OutlineSlice(BaseModel):
    """Single addressable slice in POST /inspect outline."""

    slice_id: str = Field(min_length=1, max_length=200)
    kind: SliceKind
    title: str
    tokens: int = Field(ge=0)


class InspectResponse(BaseModel):
    """POST /inspect response body."""

    outline: list[OutlineSlice] = Field(default_factory=list, max_length=200)
    warnings: list[WarningItem] = Field(default_factory=list)


class OpenRequest(BaseModel):
    """POST /open request body."""

    contract: ContractVersion
    url: str
    slice_id: str = Field(min_length=1, max_length=200)
    account: AccountCredentials | None = None


class OpenResponse(BaseModel):
    """POST /open response body."""

    slice_id: str = Field(min_length=1, max_length=200)
    kind: SliceKind
    content: str
    date: datetime.date | None = None
    warnings: list[WarningItem] = Field(default_factory=list)