"""The official limit: a /find reply is at most 64 KiB as sent."""
import json

import httpx
import respx
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import app
from app.routes.find import (MAX_REPLY_BYTES, cache, get_settings,
                             serialize_within_limit)
from app.schemas.models import FindResultItem


def item(url_length: int) -> FindResultItem:
    base = "https://example.org/"
    return FindResultItem(url=base + "a" * (url_length - len(base)), title="t",
                          date=None, trust=0.5, why="w")


def items_of_size(total: int) -> list[FindResultItem]:
    """Two results whose serialized reply is exactly `total` bytes."""
    small = len(serialize_within_limit([item(100), item(100)]))
    extra = total - small
    return [item(100 + extra // 2), item(100 + extra - extra // 2)]


def test_exactly_64_kib_is_kept():
    body = serialize_within_limit(items_of_size(MAX_REPLY_BYTES))
    assert MAX_REPLY_BYTES == 65536 and len(body) == 65536
    assert len(json.loads(body)["results"]) == 2


def test_one_byte_over_drops_the_lowest_ranked():
    items = items_of_size(MAX_REPLY_BYTES)
    longer = item(len(str(items[1].url)) + 1)
    body = serialize_within_limit([items[0], longer])
    assert len(body) <= MAX_REPLY_BYTES
    assert [r["url"] for r in json.loads(body)["results"]] == [str(items[0].url)]


@respx.mock
def test_large_multibyte_reply_from_the_endpoint_fits():
    pages = [{"url": f"https://s{i}.example.com/" + "\U0001F600" * 1900,
              "title": "widget " + "\U0001F600" * 300} for i in range(12)]
    respx.post("https://ydc-index.io/v1/search").mock(
        return_value=httpx.Response(200, json={"results": {"web": pages}}))
    cache.clear()
    app.dependency_overrides[get_settings] = lambda: Settings(_env_file=None, YDC_API_KEY="k")
    try:
        reply = TestClient(app).post(
            "/find", json={"contract": "agent-search/1", "query": "widget",
                           "role": None, "freshness": None})
    finally:
        app.dependency_overrides.clear()
    assert reply.status_code == 200
    assert reply.headers["content-type"] == "application/json"
    assert len(reply.content) <= MAX_REPLY_BYTES
    assert 0 < len(reply.json()["results"]) < 10
