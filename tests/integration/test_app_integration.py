"""Integration tests for FastAPI app wiring, routing, and contract error handling."""

from fastapi.testclient import TestClient

from app.main import app
from app.schemas.models import Page
from app.services import pages
from app.services.parsing import ParsedSection
from app.utils.cache import TTLCache


client = TestClient(app, raise_server_exceptions=False)


def test_required_routes_are_registered():
    paths = set(app.openapi()["paths"].keys())
    assert {"/find", "/inspect", "/open"}.issubset(paths)
    assert app.router.redirect_slashes is False


def test_trailing_slashes_do_not_redirect():
    for path in ("/find/", "/inspect/", "/open/"):
        response = client.post(
            path,
            json={"contract": "agent-search/1", "query": "test", "url": "https://example.com", "slice_id": "s1"},
            follow_redirects=False,
        )
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "not_found"


def test_not_found_and_method_not_allowed_use_contract_envelope():
    missing = client.post("/does-not-exist", json={})
    assert missing.status_code == 404
    assert set(missing.json().keys()) == {"error"}
    assert missing.json()["error"]["code"] == "not_found"

    for path in ("/find", "/inspect", "/open"):
        wrong_method = client.get(path)
        assert wrong_method.status_code == 405
        assert set(wrong_method.json().keys()) == {"error"}
        assert wrong_method.json()["error"]["code"] == "unsupported"


def test_validation_error_uses_contract_envelope_without_echoing_secrets():
    secret = "super-secret-password-123"
    response = client.post(
        "/inspect",
        json={"contract": "bad-version", "account": {"password": secret}},
    )
    assert response.status_code == 400
    body = response.json()
    assert body["error"]["code"] == "unsupported"
    assert secret not in response.text


def test_unsafe_url_uses_blocked_contract_envelope():
    for path, payload in (
        ("/inspect", {"contract": "agent-search/1", "url": "http://127.0.0.1/", "query": "test"}),
        ("/open", {"contract": "agent-search/1", "url": "http://127.0.0.1/", "slice_id": "s1"}),
    ):
        response = client.post(path, json=payload)
        assert response.status_code == 400
        assert response.json()["error"]["code"] == "blocked"


def test_unexpected_exception_uses_safe_internal_error_envelope(monkeypatch):
    async def boom(*args, **kwargs):
        raise RuntimeError("secret database token xyz")

    monkeypatch.setattr(pages, "load_page", boom)
    monkeypatch.setattr(pages, "_cache", TTLCache())

    response = client.post(
        "/inspect",
        json={"contract": "agent-search/1", "url": "https://example.com/page", "query": "test"},
    )
    assert response.status_code == 500
    body = response.json()
    assert body == {"error": {"code": "internal", "message": "Internal server error."}}
    assert "secret database token xyz" not in response.text


def test_inspect_and_open_are_reachable_through_main_app(monkeypatch):
    async def fake_load(url, **kwargs):
        return Page(
            url=url,
            access="ok",
            sections=[ParsedSection(id="s1", heading="Overview", level=1, text="Hello integration.")],
            retrieved_at="2026-12-26T00:00:00Z",
        )

    monkeypatch.setattr(pages, "load_page", fake_load)
    monkeypatch.setattr(pages, "_cache", TTLCache())

    inspect_res = client.post(
        "/inspect",
        json={"contract": "agent-search/1", "url": "https://example.com/docs", "query": "overview"},
    )
    assert inspect_res.status_code == 200
    assert inspect_res.json()["outline"][0]["slice_id"] == "s1"

    open_res = client.post(
        "/open",
        json={"contract": "agent-search/1", "url": "https://example.com/docs", "slice_id": "s1"},
    )
    assert open_res.status_code == 200
    assert open_res.json()["content"] == "Hello integration."
