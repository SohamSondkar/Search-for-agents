"""Broken characters (lone surrogates) must not crash /find."""
import httpx
import pytest
import respx
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import app
from app.routes.find import cache, get_settings

URL = "https://ydc-index.io/v1/search"


@pytest.fixture
def client():
    cache.clear()
    app.dependency_overrides[get_settings] = lambda: Settings(_env_file=None, YDC_API_KEY="k")
    yield TestClient(app, raise_server_exceptions=False)
    app.dependency_overrides.clear()


def send(client, query="widget", role="null"):
    # raw bytes, because the broken character only exists as a JSON escape
    body = ('{"contract": "agent-search/1", "query": "%s", "role": %s, "freshness": null}'
            % (query, role))
    return client.post("/find", content=body.encode(),
                       headers={"Content-Type": "application/json"})


@respx.mock
def test_broken_character_from_the_provider(client):
    reply = (rb'{"results": {"web": ['
             rb'{"url": "https://a.example.com/x", "title": "widget \ud800 bad",'
             rb' "description": "widget \udfff", "page_age": "\ud800"},'
             rb'{"url": "https://b.example.com/\ud800", "title": "widget"}]}}')
    respx.post(URL).mock(return_value=httpx.Response(200, content=reply))
    response = send(client)
    assert response.status_code == 200
    results = response.json()["results"]
    assert [r["url"] for r in results] == ["https://a.example.com/x"]
    assert results[0]["title"] == "widget ? bad"


@respx.mock
def test_broken_character_in_the_request(client):
    respx.post(URL).mock(return_value=httpx.Response(200, json={"results": {"web": []}}))
    response = send(client, query=r"widget \ud800", role=r'"finance \udc00"')
    assert response.status_code == 200
