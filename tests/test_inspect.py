from fastapi.testclient import TestClient

from app.dev_app import app
from app.schemas.m2_placeholder import Page, Section
from app.services import pages

client = TestClient(app)


def test_outline_has_preview_not_full_text_and_is_cached(monkeypatch):
    calls = []

    async def fake_load(url):
        calls.append(url)
        section = Section(id="s1", heading="Install", level=2, text="word " * 100,
                          hidden_text=["secret"])
        return Page(url=url, access="ok", sections=[section], retrieved_at="now")

    monkeypatch.setattr(pages, "load_page", fake_load)
    for _ in range(2):
        body = client.post("/inspect", json={"url": "https://example.com/a"}).json()
    section = body["sections"][0]
    assert section["chars"] == 500 and len(section["preview"]) == 160
    assert "text" not in section and "hidden_text" not in section
    assert len(calls) == 1


def test_unsafe_url_is_refused():
    assert client.post("/inspect", json={"url": "http://127.0.0.1/"}).status_code == 400
