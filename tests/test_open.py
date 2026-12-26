"""Contract tests for /inspect and /open."""
import pytest
from fastapi.testclient import TestClient

from app.dev_app import app
from app.schemas.m2_placeholder import Page, Section
from app.services import pages
from app.services.slices import split_text
from app.utils.cache import TTLCache

client = TestClient(app)
BASE = {"contract": "agent-search/1", "url": "https://example.com/w"}


@pytest.fixture(autouse=True)
def fake_page(monkeypatch):
    async def fake_load(url):
        if url.endswith("blocked"):
            return Page(url=url, access="blocked", error="HTTP 403", retrieved_at="now")
        sections = [
            Section(id="s1", heading="Intro", level=1, text="Widget is a tool."),
            Section(id="s2", heading="Versions", level=2, text="v | date\n3.12 | 2026",
                    hidden_text=["secret"]),
        ]
        return Page(url=url, access="ok", updated="2026-12-08T10:00:00Z",
                    sections=sections, retrieved_at="now")

    monkeypatch.setattr(pages, "load_page", fake_load)
    monkeypatch.setattr(pages, "_cache", TTLCache())


def post(path, **body):
    return client.post(path, json={**BASE, **body})


def test_inspect_puts_query_match_first():
    result = post("/inspect", query="versions").json()
    assert result["outline"][0] == {"slice_id": "s2", "kind": "table",
                                    "title": "Versions", "tokens": 5}
    assert result["warnings"][0]["code"] == "hidden_text"


def test_open_returns_the_requested_slice():
    result = post("/open", slice_id="s2").json()
    assert result == {"slice_id": "s2", "kind": "table", "content": "v | date\n3.12 | 2026",
                      "date": "2026-12-08", "warnings": []}


def test_errors_use_contract_shape():
    response = post("/open", slice_id="s9")
    assert response.status_code == 404
    assert response.json() == {"error": {"code": "not_found", "message": "No such slice."}}
    assert client.post("/open", json={}).json()["error"]["code"] == "invalid_request"


def test_unsafe_url(monkeypatch):
    monkeypatch.undo()  # use the real loader and safety check
    response = post("/inspect", url="http://127.0.0.1/", query="q")
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "unsafe_url"


def test_blocked_page():
    url = "https://example.com/blocked"
    result = post("/inspect", url=url, query="q").json()
    assert result == {"outline": [], "warnings": [{"code": "blocked", "detail": "HTTP 403"}]}
    assert post("/open", url=url, slice_id="s1").json()["error"]["code"] == "blocked"


def test_hidden_text_is_a_separate_untrusted_slice():
    ids = [s["slice_id"] for s in post("/inspect", query="secret").json()["outline"]]
    assert ids[0] == "s2.h"
    result = post("/open", slice_id="s2.h").json()
    assert (result["kind"], result["content"]) == ("hidden", "secret")
    assert result["warnings"][0]["code"] == "injection_risk"


def test_long_text_is_split_without_losing_words():
    text = "\n".join(f"row {n} | value {n}" for n in range(100))
    parts = split_text(text, 200)
    assert all(len(part) <= 200 for part in parts)
    assert "\n".join(parts) == text
