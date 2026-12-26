"""Tests /find with a fake search provider, so no key or internet is needed."""
import httpx
import pytest
import respx
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import app
from app.routes.find import cache, get_settings


def ask(query="widget", **extra):
    return {"contract": "agent-search/1", "query": query, "role": None, "freshness": None, **extra}

URL = "https://ydc-index.io/v1/search"
FAKE = {"results": {"web": [
    {"url": "https://medium.com/p/1", "title": "Widget tips", "description": "widget", "snippets": ["a"]},
    {"url": "https://widget.org/docs", "title": "Widget docs", "snippets": ["widget docs"],
     "page_age": "2025-10-01T00:00:00"},
    {"url": "javascript:alert(1)", "title": "bad"},
    "not an object",
]}}


@pytest.fixture
def client():
    cache.clear()
    app.dependency_overrides[get_settings] = lambda: Settings(_env_file=None, YDC_API_KEY="test-key")
    yield TestClient(app)
    app.dependency_overrides.clear()


@respx.mock
def test_returns_ranked_results_and_uses_cache(client):
    route = respx.post(URL).mock(return_value=httpx.Response(200, json=FAKE))
    body = ask("widget docs")
    first = client.post("/find", json=body)
    assert first.status_code == 200
    urls = [r["url"] for r in first.json()["results"]]
    assert urls == ["https://widget.org/docs", "https://medium.com/p/1"]
    assert route.calls[0].request.headers["X-API-Key"] == "test-key"
    client.post("/find", json=body)
    assert route.call_count == 1


@respx.mock
def test_retries_a_temporary_failure(client):
    respx.post(URL).mock(side_effect=[httpx.Response(500), httpx.Response(200, json=FAKE)])
    assert client.post("/find", json=ask()).status_code == 200


@respx.mock
def test_bad_key_is_not_retried_or_leaked(client):
    route = respx.post(URL).mock(return_value=httpx.Response(401))
    response = client.post("/find", json=ask())
    assert response.status_code == 502
    assert "test-key" not in response.text
    assert route.call_count == 1


@respx.mock
@pytest.mark.parametrize("reply", [
    httpx.Response(200, text="<html>"), httpx.Response(200, json=[1]),
])
def test_malformed_provider_reply(client, reply):
    respx.post(URL).mock(return_value=reply)
    assert client.post("/find", json=ask()).status_code == 502


@respx.mock
def test_timeout(client):
    respx.post(URL).mock(side_effect=httpx.ConnectTimeout("slow"))
    assert client.post("/find", json=ask()).status_code == 502


@pytest.mark.parametrize("body", [{}, ask("  "), {"query": "x"}, ask(contract="other"), ask(freshness={"max_age_days": 0})])
def test_bad_request(client, body):
    assert client.post("/find", json=body).status_code in (400, 422)


def test_missing_key(client):
    app.dependency_overrides[get_settings] = lambda: Settings(_env_file=None, YDC_API_KEY="")
    assert client.post("/find", json=ask()).status_code == 503


@respx.mock
def test_reply_matches_the_official_fields(client):
    respx.post(URL).mock(return_value=httpx.Response(200, json=FAKE))
    results = client.post("/find", json=ask("widget docs", account={"x": 1})).json()["results"]
    assert set(results[0]) == {"url", "title", "date", "trust", "why"}
    assert results[0]["date"] == "2025-10-01" and results[1]["date"] is None
    assert all(0 <= r["trust"] <= 1 and len(r["why"]) <= 300 for r in results)


@respx.mock
def test_freshness_limit_and_ten_result_cap(client):
    pages = [{"url": f"https://s{i}.example.com/a", "title": "widget"} for i in range(15)]
    pages.append({"url": "https://old.example.com/a", "title": "widget", "page_age": "2001-01-01T00:00:00"})
    respx.post(URL).mock(return_value=httpx.Response(200, json={"results": {"web": pages}}))
    results = client.post("/find", json=ask(freshness={"max_age_days": 30})).json()["results"]
    assert len(results) == 10
    assert all("old." not in r["url"] for r in results)


def test_no_redirects_and_unsupported_source(client):
    assert client.post("/find/", json=ask(), follow_redirects=False).status_code == 404
    assert client.post("/find", json=ask(source={"search_url": "https://x.example"})).status_code == 501


@respx.mock
def test_role_adds_a_second_search_and_survives_its_failure(client):
    route = respx.post(URL).mock(side_effect=[
        httpx.Response(200, json=FAKE), httpx.Response(401)])
    response = client.post("/find", json=ask("widget docs", role="finance"))
    assert response.status_code == 200 and response.json()["results"]
    assert route.call_count == 2
    assert b"pricing" in route.calls[1].request.content
