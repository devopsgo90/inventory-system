/**
 * Unit tests for the API client (T-610): bearer attachment, single-flight
 * refresh on 401 with request replay, listener notification, and error
 * normalisation. The api instance runs against a fake adapter; the refresh
 * call is a bare axios.post, spied directly.
 */
import axios, { AxiosError, type AxiosResponse } from "axios";
import { beforeEach, describe, expect, it, vi } from "vitest";
import {
  ApiError,
  api,
  clearAccessToken,
  currentAccessToken,
  hasAccessToken,
  onUnauthenticated,
  setAccessToken,
  toApiError,
} from "./client";

type Recorded = { url: string; auth?: string };

function envelope(
  code: string,
  message: string,
  details?: { field: string; message: string }[],
) {
  return { error: { code, message, details: details ?? [], request_id: "req-1" } };
}

function httpError(config: unknown, status: number, data: unknown): AxiosError {
  const response = {
    status,
    data,
    statusText: "",
    headers: {},
    config,
  } as unknown as AxiosResponse;
  return new AxiosError(
    "request failed",
    "ERR_BAD_RESPONSE",
    config as never,
    {},
    response,
  );
}

function ok(data: unknown = {}): AxiosResponse {
  return {
    status: 200,
    data,
    statusText: "",
    headers: {},
    config: {},
  } as unknown as AxiosResponse;
}

function fail401(): Promise<AxiosResponse> {
  return Promise.reject(httpError({}, 401, envelope("UNAUTHENTICATED", "Token expired")));
}

beforeEach(() => {
  clearAccessToken();
  vi.restoreAllMocks();
});

describe("bearer header", () => {
  it("attaches the live token to every request", async () => {
    const seen: Recorded[] = [];
    api.defaults.adapter = async (config) => {
      seen.push({
        url: config.url ?? "",
        auth: (config.headers.Authorization as string | undefined) ?? undefined,
      });
      return ok({ ok: true });
    };
    setAccessToken("TOKEN", 3600);
    await api.get("/items");
    expect(seen[0]?.auth).toBe("Bearer TOKEN");
  });

  it("omits the header once the token is expired", async () => {
    setAccessToken("TOKEN", -1);
    expect(hasAccessToken()).toBe(false);
    expect(currentAccessToken()).toBeNull();
  });
});

describe("single-flight refresh", () => {
  it("refreshes once for concurrent 401s and replays each request", async () => {
    const posts = vi.spyOn(axios, "post").mockResolvedValue({
      data: { access_token: "FRESH", expires_in: 900, token_type: "bearer" },
    });
    const attempts: Recorded[] = [];
    api.defaults.adapter = async (config) => {
      const auth = config.headers.Authorization as string | undefined;
      attempts.push({ url: config.url ?? "", auth });
      if (auth === "Bearer FRESH") return ok({ done: true });
      throw httpError(config, 401, envelope("UNAUTHENTICATED", "expired"));
    };

    setAccessToken("OLD", 3600);
    const results = await Promise.all([
      api.get("/items"),
      api.get("/stock"),
      api.get("/transactions"),
    ]);
    expect(results.every((r) => r.data.done)).toBe(true);
    expect(posts).toHaveBeenCalledTimes(1); // single flight
    const retries = attempts.filter((a) => a.auth === "Bearer FRESH");
    expect(retries).toHaveLength(3); // every original replayed once
    expect(currentAccessToken()).toBe("FRESH");
  });

  it("clears the session and notifies listeners when refresh fails", async () => {
    const posts = vi
      .spyOn(axios, "post")
      .mockRejectedValue(httpError({}, 401, envelope("UNAUTHENTICATED", "no cookie")));
    const listener = vi.fn();
    const unsubscribe = onUnauthenticated(listener);
    api.defaults.adapter = fail401;

    setAccessToken("OLD", 3600);
    await expect(api.get("/items")).rejects.toBeInstanceOf(ApiError);
    expect(listener).toHaveBeenCalledTimes(1);
    expect(posts).toHaveBeenCalledTimes(1);
    expect(hasAccessToken()).toBe(false);
    unsubscribe();
  });

  it("never refreshes for auth endpoint 401s", async () => {
    const posts = vi.spyOn(axios, "post");
    const listener = vi.fn();
    const unsubscribe = onUnauthenticated(listener);
    api.defaults.adapter = (config) => {
      throw httpError(config, 401, envelope("BAD_CREDENTIALS", "wrong password"));
    };
    await expect(
      api.post("/auth/login", { username: "u", password: "p" }),
    ).rejects.toBeInstanceOf(ApiError);
    expect(posts).not.toHaveBeenCalled();
    expect(listener).not.toHaveBeenCalled();
    unsubscribe();
  });

  it("replays a request at most once (no infinite 401 loop)", async () => {
    vi.spyOn(axios, "post").mockResolvedValue({
      data: { access_token: "FRESH", expires_in: 900, token_type: "bearer" },
    });
    let calls = 0;
    api.defaults.adapter = (config) => {
      calls += 1;
      return Promise.reject(
        httpError(config, 401, envelope("UNAUTHENTICATED", "expired")),
      );
    };
    setAccessToken("OLD", 3600);
    await expect(api.get("/items")).rejects.toBeInstanceOf(ApiError);
    expect(calls).toBe(2); // original + one replay, then failure surfaces
  });
});

describe("error normalisation", () => {
  it("maps the error envelope onto ApiError fields", async () => {
    api.defaults.adapter = () => {
      throw httpError(
        {},
        422,
        envelope("VALIDATION_ERROR", "Request validation failed.", [
          { field: "name", message: "Field required" },
        ]),
      );
    };
    const err = await api.post("/items", {}).catch((e: unknown) => e);
    expect(err).toBeInstanceOf(ApiError);
    const apiErr = err as ApiError;
    expect(apiErr.code).toBe("VALIDATION_ERROR");
    expect(apiErr.status).toBe(422);
    expect(apiErr.requestId).toBe("req-1");
    expect(apiErr.fieldErrors.name).toBe("Field required");
  });

  it("classifies transport failures as NETWORK", () => {
    const err = toApiError(new AxiosError("Network Error", "ERR_NETWORK"));
    expect(err.code).toBe("NETWORK");
    expect(err.status).toBe(0);
  });
});
