"""Contract tests for /inspect and /open."""
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.routes.contract import install_error_handlers
from app.routes.inspect import router as inspect_router
from app.routes.open import router as open_router
from app.schemas.models import Page
from app.services import pages, slices
from app.services.security import SecurityCategory, SecurityFlag
from app.services.parsing import ParsedSection
from app.services.slices import split_text
from app.utils.cache import TTLCache

app = FastAPI()
install_error_handlers(app)
app.include_router(inspect_router)
app.include_router(open_router)
client = TestClient(app)
BASE = {"contract": "agent-search/1", "url": "https://example.com/w"}


@pytest.fixture(autouse=True)
def fake_page(monkeypatch):
    async def fake_load(url, **kwargs):
        if url.endswith("blocked"):
            return Page(url=url, access="blocked", error="HTTP 403", retrieved_at="2026-12-26T00:00:00Z")
        sections = [
            ParsedSection(id="s1", heading="Intro", level=1, text="Widget is a tool."),
            ParsedSection(id="s2", heading="Versions", level=2, text="v | date\n3.12 | 2026",
                    hidden_text=["secret"]),
        ]
        return Page(url=url, access="ok", updated="2026-12-08",
                    sections=sections, retrieved_at="2026-12-26T00:00:00Z")

    monkeypatch.setattr(pages, "load_page", fake_load)
    monkeypatch.setattr(pages, "_cache", TTLCache())


def post(path, **body):
    return client.post(path, json={**BASE, **body})


def test_inspect_puts_query_match_first():
    result = post("/inspect", query="versions").json()
    assert result["outline"][0] == {"slice_id": "s2", "kind": "table",
                                    "title": "Versions", "tokens": 5}
    assert result["warnings"][0]["code"] == "other"


def test_open_returns_the_requested_slice():
    result = post("/open", slice_id="s2").json()
    assert result == {"slice_id": "s2", "kind": "table", "content": "v | date\n3.12 | 2026",
                      "date": "2026-12-08", "warnings": []}


def test_errors_use_contract_shape():
    response = post("/open", slice_id="s9")
    assert response.status_code == 404
    assert response.json() == {"error": {"code": "not_found", "message": "No such slice."}}
    assert client.post("/open", json={}).json()["error"]["code"] == "unsupported"


def test_unsafe_url(monkeypatch):
    monkeypatch.undo()  # use the real loader and safety check
    response = post("/inspect", url="http://127.0.0.1/", query="q")
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "blocked"


def test_blocked_page():
    url = "https://example.com/blocked"
    result = post("/inspect", url=url, query="q").json()
    assert result == {"outline": [], "warnings": [{"code": "other", "detail": "blocked: HTTP 403"}]}
    assert post("/open", url=url, slice_id="s1").json()["error"]["code"] == "blocked"


def test_hidden_text_is_a_separate_untrusted_slice():
    ids = [s["slice_id"] for s in post("/inspect", query="secret").json()["outline"]]
    assert ids[0] == "s2.h"
    result = post("/open", slice_id="s2.h").json()
    assert (result["kind"], result["content"]) == ("section", "secret")
    assert [w["code"] for w in result["warnings"]] == ["other"]


def test_long_text_is_split_without_losing_words():
    text = "\n".join(f"row {n} | value {n}" for n in range(100))
    parts = split_text(text, 200)
    assert all(len(part) <= 200 for part in parts)
    assert "\n".join(parts) == text


def test_security_flags_become_warnings_and_content_is_unchanged(monkeypatch):
    flag = SecurityFlag("Looks like an instruction", 0, 6, SecurityCategory.INSTRUCTION_OVERRIDE, 0.9)
    monkeypatch.setattr(slices, "check_injection", lambda text: [flag])
    result = post("/open", slice_id="s1").json()
    assert result["content"] == "Widget is a tool."
    assert result["warnings"] == [
        {"code": "injection", "detail": "Looks like an instruction (characters 0-6)"}]
