import pytest
from fastapi.testclient import TestClient

from app.dev_app import app
from app.schemas.m2_placeholder import Page, Section
from app.services import pages
from app.utils.cache import TTLCache

client = TestClient(app)


@pytest.fixture(autouse=True)
def fake_page(monkeypatch):
    async def fake_load(url):
        sections = [
            Section(id="s1", heading="Intro", level=1, text="Widget is a tool."),
            Section(id="s2", heading="Versions", level=2,
                    text="Minimum supported version is 3.12\nOther text",
                    hidden_text=["minimum supported version is 1.0"]),
        ]
        return Page(url=url, access="ok", sections=sections, retrieved_at="now")

    monkeypatch.setattr(pages, "load_page", fake_load)
    monkeypatch.setattr(pages, "_cache", TTLCache())


def ask(**extra):
    body = {"url": "https://example.com/w", "need": "minimum supported version", **extra}
    return client.post("/open", json=body).json()


def test_returns_verbatim_visible_quote():
    assert [e["quote"] for e in ask()["evidence"]] == ["Minimum supported version is 3.12"]


def test_section_filter_and_unknown_id():
    result = ask(section_ids=["s1", "s9"])
    assert result["evidence"] == []
    assert result["warnings"] == ["Unknown section_ids: s9"]


def test_character_budget():
    assert ask(max_chars=10)["evidence"] == []
