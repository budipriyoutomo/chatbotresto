import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError, apiFetch, clearSession, readSession, storeSession } from "@/lib/api";

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function stubFetch(...responses: Response[]) {
  const fetchMock = vi.fn();
  for (const response of responses) fetchMock.mockResolvedValueOnce(response);
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

beforeEach(() => {
  clearSession();
});

describe("apiFetch", () => {
  it("unwraps the success envelope so callers never touch `data` themselves", async () => {
    stubFetch(jsonResponse({ data: { id: "1", name: "Kopi" }, meta: {} }));

    const result = await apiFetch<{ id: string; name: string }>("/brands");

    expect(result.data).toEqual({ id: "1", name: "Kopi" });
    expect(result.meta).toEqual({});
  });

  it("sends the bearer token once a session exists", async () => {
    storeSession({ accessToken: "tok-1", refreshToken: "ref-1" });
    const fetchMock = stubFetch(jsonResponse({ data: [], meta: {} }));

    await apiFetch("/brands");

    const headers = new Headers(fetchMock.mock.calls[0][1].headers);
    expect(headers.get("Authorization")).toBe("Bearer tok-1");
  });

  it("omits the Authorization header entirely when signed out", async () => {
    const fetchMock = stubFetch(jsonResponse({ data: [], meta: {} }));

    await apiFetch("/brands");

    const headers = new Headers(fetchMock.mock.calls[0][1].headers);
    expect(headers.has("Authorization")).toBe(false);
  });

  it("turns the error envelope into an ApiError carrying code and message", async () => {
    stubFetch(
      jsonResponse(
        { error: { code: "RESOURCE_NOT_FOUND", message: "Outlet tidak ditemukan", details: [] } },
        404,
      ),
    );

    const error = await apiFetch("/outlets/x").catch((e: unknown) => e);

    expect(error).toBeInstanceOf(ApiError);
    expect((error as ApiError).code).toBe("RESOURCE_NOT_FOUND");
    expect((error as ApiError).status).toBe(404);
    expect((error as ApiError).message).toBe("Outlet tidak ditemukan");
  });

  it("still produces an ApiError when the body is not the documented envelope", async () => {
    // A proxy or gateway can return HTML on a 502; the UI must not crash on it.
    stubFetch(new Response("<html>502</html>", { status: 502 }));

    const error = (await apiFetch("/brands").catch((e: unknown) => e)) as ApiError;

    expect(error).toBeInstanceOf(ApiError);
    expect(error.status).toBe(502);
    expect(error.code).toBe("INTERNAL_ERROR");
  });

  it("reports an unreachable API as an ApiError, not a raw TypeError", async () => {
    const fetchMock = vi.fn().mockRejectedValue(new TypeError("Failed to fetch"));
    vi.stubGlobal("fetch", fetchMock);

    const error = (await apiFetch("/brands").catch((e: unknown) => e)) as ApiError;

    expect(error).toBeInstanceOf(ApiError);
    expect(error.code).toBe("NETWORK_ERROR");
  });

  it("returns nothing for a 204 instead of trying to parse an empty body", async () => {
    stubFetch(new Response(null, { status: 204 }));

    const result = await apiFetch("/brands/1", { method: "DELETE" });

    expect(result.data).toBeNull();
  });

  it("serialises a JSON body and sets the content type", async () => {
    const fetchMock = stubFetch(jsonResponse({ data: {}, meta: {} }, 201));

    await apiFetch("/brands", { method: "POST", body: { name: "Kopi" } });

    const [, init] = fetchMock.mock.calls[0];
    expect(init.method).toBe("POST");
    expect(init.body).toBe(JSON.stringify({ name: "Kopi" }));
    expect(new Headers(init.headers).get("Content-Type")).toBe("application/json");
  });

  it("drops empty query params so the API is not sent `?q=`", async () => {
    const fetchMock = stubFetch(jsonResponse({ data: [], meta: {} }));

    await apiFetch("/menus", { query: { q: "", brand_id: "b1", page: 2 } });

    const url = fetchMock.mock.calls[0][0] as string;
    expect(url).toContain("brand_id=b1");
    expect(url).toContain("page=2");
    expect(url).not.toContain("q=");
  });
});

describe("session refresh", () => {
  it("refreshes once on a 401 and replays the original request", async () => {
    storeSession({ accessToken: "stale", refreshToken: "ref-1" });
    const fetchMock = stubFetch(
      jsonResponse({ error: { code: "AUTH_TOKEN_EXPIRED", message: "expired" } }, 401),
      jsonResponse({ data: { access_token: "fresh", refresh_token: "ref-2" }, meta: {} }),
      jsonResponse({ data: [{ id: "1" }], meta: {} }),
    );

    const result = await apiFetch<{ id: string }[]>("/brands");

    expect(result.data).toEqual([{ id: "1" }]);
    expect(fetchMock).toHaveBeenCalledTimes(3);
    expect(readSession()?.accessToken).toBe("fresh");
    // The replay must carry the new token, or the retry is pointless.
    const replayHeaders = new Headers(fetchMock.mock.calls[2][1].headers);
    expect(replayHeaders.get("Authorization")).toBe("Bearer fresh");
  });

  it("gives up and clears the session when the refresh itself fails", async () => {
    storeSession({ accessToken: "stale", refreshToken: "ref-1" });
    stubFetch(
      jsonResponse({ error: { code: "AUTH_TOKEN_EXPIRED", message: "expired" } }, 401),
      jsonResponse({ error: { code: "AUTH_TOKEN_INVALID", message: "nope" } }, 401),
    );

    const error = (await apiFetch("/brands").catch((e: unknown) => e)) as ApiError;

    expect(error.status).toBe(401);
    expect(readSession()).toBeNull();
  });

  it("does not try to refresh when there is no session to refresh", async () => {
    const fetchMock = stubFetch(
      jsonResponse({ error: { code: "AUTH_TOKEN_INVALID", message: "no token" } }, 401),
    );

    await apiFetch("/brands").catch(() => undefined);

    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("never tries to refresh a failing refresh call itself", async () => {
    // Otherwise a rejected refresh recurses into another refresh.
    storeSession({ accessToken: "stale", refreshToken: "ref-1" });
    const fetchMock = stubFetch(
      jsonResponse({ error: { code: "AUTH_TOKEN_INVALID", message: "nope" } }, 401),
    );

    await apiFetch("/auth/refresh", { method: "POST", skipAuthRefresh: true }).catch(
      () => undefined,
    );

    expect(fetchMock).toHaveBeenCalledTimes(1);
  });
});
