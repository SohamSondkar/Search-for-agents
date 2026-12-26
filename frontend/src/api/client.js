export const CONTRACT_VERSION = "agent-search/1";

export class ApiClientError extends Error {
  constructor(message, { code = "internal", status = 0 } = {}) {
    super(message);
    this.name = "ApiClientError";
    this.code = code;
    this.status = status;
  }
}

async function postJson(path, payload, { signal, fetchImpl = fetch } = {}) {
  let response;
  try {
    response = await fetchImpl(path, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Accept: "application/json",
      },
      body: JSON.stringify(payload),
      signal,
    });
  } catch (err) {
    if (err?.name === "AbortError") {
      throw err;
    }
    throw new ApiClientError(
      "Unable to reach the backend service. Confirm the API server is running on 127.0.0.1:8787.",
      { code: "network_error", status: 0 }
    );
  }

  let data = null;
  try {
    data = await response.json();
  } catch {
    data = null;
  }

  if (!response.ok) {
    const code = data?.error?.code || "internal";
    const message =
      data?.error?.message ||
      `Request failed with HTTP ${response.status}.`;
    throw new ApiClientError(message, { code, status: response.status });
  }

  if (!data || typeof data !== "object") {
    throw new ApiClientError("Backend returned an invalid JSON response.", {
      code: "internal",
      status: response.status,
    });
  }

  return data;
}

export async function findSources(
  { query, role = "", maxAgeDays = null },
  options = {}
) {
  const trimmedQuery = typeof query === "string" ? query.trim() : "";
  if (!trimmedQuery) {
    throw new ApiClientError("Search query must not be empty.", {
      code: "unsupported",
      status: 400,
    });
  }

  const trimmedRole = typeof role === "string" ? role.trim() : "";
  const parsedDays =
    maxAgeDays !== null && maxAgeDays !== "" && maxAgeDays !== undefined
      ? Number(maxAgeDays)
      : null;

  if (
    parsedDays !== null &&
    (!Number.isInteger(parsedDays) || parsedDays <= 0)
  ) {
    throw new ApiClientError("Freshness max age must be a positive integer.", {
      code: "unsupported",
      status: 400,
    });
  }

  const payload = {
    contract: CONTRACT_VERSION,
    query: trimmedQuery,
    role: trimmedRole || null,
    freshness: parsedDays !== null ? { max_age_days: parsedDays } : null,
  };

  return postJson("/find", payload, options);
}

export async function inspectPage({ url, query }, options = {}) {
  const trimmedUrl = typeof url === "string" ? url.trim() : "";
  const trimmedQuery = typeof query === "string" ? query.trim() : "";

  if (!trimmedUrl) {
    throw new ApiClientError("Target URL is required to inspect a page.", {
      code: "unsupported",
      status: 400,
    });
  }

  const payload = {
    contract: CONTRACT_VERSION,
    url: trimmedUrl,
    query: trimmedQuery || "overview",
  };

  return postJson("/inspect", payload, options);
}

export async function openSlice({ url, sliceId }, options = {}) {
  const trimmedUrl = typeof url === "string" ? url.trim() : "";
  const trimmedSliceId = typeof sliceId === "string" ? sliceId.trim() : "";

  if (!trimmedUrl || !trimmedSliceId) {
    throw new ApiClientError("Both URL and slice ID are required to open content.", {
      code: "unsupported",
      status: 400,
    });
  }

  const payload = {
    contract: CONTRACT_VERSION,
    url: trimmedUrl,
    slice_id: trimmedSliceId,
  };

  return postJson("/open", payload, options);
}
