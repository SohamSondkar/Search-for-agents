import test from "node:test";
import assert from "node:assert/strict";

import {
  ApiClientError,
  CONTRACT_VERSION,
  findSources,
  inspectPage,
  openSlice,
} from "../src/api/client.js";

function mockFetch(status, body) {
  const calls = [];
  const fetchImpl = async (url, init) => {
    calls.push({ url, init, parsedBody: JSON.parse(init.body) });
    return {
      ok: status >= 200 && status < 300,
      status,
      async json() {
        return body;
      },
    };
  };
  return { fetchImpl, calls };
}

test("findSources sends agent-search/1 payload and parses results", async () => {
  const expected = {
    results: [
      {
        url: "https://example.com/docs",
        title: "Docs",
        date: "2026-10-01",
        trust: 0.9,
        why: "official source",
      },
    ],
  };
  const { fetchImpl, calls } = mockFetch(200, expected);

  const res = await findSources(
    { query: "  python asyncio ", role: "engineer", maxAgeDays: "30" },
    { fetchImpl }
  );

  assert.deepEqual(res, expected);
  assert.equal(calls[0].url, "/find");
  assert.deepEqual(calls[0].parsedBody, {
    contract: CONTRACT_VERSION,
    query: "python asyncio",
    role: "engineer",
    freshness: { max_age_days: 30 },
  });
});

test("findSources rejects blank query and invalid freshness locally", async () => {
  await assert.rejects(
    () => findSources({ query: "   " }),
    (err) => err instanceof ApiClientError && err.code === "unsupported"
  );
  await assert.rejects(
    () => findSources({ query: "test", maxAgeDays: 0 }),
    (err) => err instanceof ApiClientError && err.code === "unsupported"
  );
});

test("inspectPage sends url and query and handles backend error envelope", async () => {
  const { fetchImpl } = mockFetch(400, {
    error: { code: "blocked", message: "Localhost names are not allowed" },
  });

  await assert.rejects(
    () => inspectPage({ url: "http://localhost/", query: "test" }, { fetchImpl }),
    (err) =>
      err instanceof ApiClientError &&
      err.code === "blocked" &&
      err.status === 400 &&
      err.message === "Localhost names are not allowed"
  );
});

test("openSlice sends url and slice_id and returns content", async () => {
  const expected = {
    slice_id: "s1",
    kind: "section",
    content: "Safe plain text <script>alert(1)</script>",
    date: "2026-10-01",
    warnings: [{ code: "injection", detail: "Suspicious directive" }],
  };
  const { fetchImpl, calls } = mockFetch(200, expected);

  const res = await openSlice(
    { url: "https://example.com/docs", sliceId: "s1" },
    { fetchImpl }
  );

  assert.deepEqual(res, expected);
  assert.equal(calls[0].url, "/open");
  assert.deepEqual(calls[0].parsedBody, {
    contract: CONTRACT_VERSION,
    url: "https://example.com/docs",
    slice_id: "s1",
  });
});

test("network errors throw friendly ApiClientError", async () => {
  const fetchImpl = async () => {
    throw new TypeError("Failed to fetch");
  };

  await assert.rejects(
    () => findSources({ query: "test" }, { fetchImpl }),
    (err) => err instanceof ApiClientError && err.code === "network_error"
  );
});
