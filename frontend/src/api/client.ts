/**
 * API client (T-603): axios instance with bearer header, single-flight
 * refresh on 401, and error normalisation.
 *
 * Token policy (REQUIREMENTS §8): the access token lives in memory only —
 * never in localStorage. The refresh token is an HttpOnly cookie owned by
 * the browser; on a 401 we call /auth/refresh exactly once and replay the
 * original request. If the refresh fails (or was never possible) every
 * `onUnauthenticated` listener fires so AuthProvider can drop the session.
 */
import axios, { AxiosError, type AxiosRequestConfig } from "axios";
import { API_PREFIX } from "../lib/constants";
import type { ErrorEnvelope, TokenResponse } from "./types";

/** Access tokens expiring within this margin are treated as dead. */
const SKEW_MS = 10_000;

let accessToken: string | null = null;
let expiresAt = 0;

export function setAccessToken(token: string, expiresInSec: number): void {
  accessToken = token;
  expiresAt = Date.now() + expiresInSec * 1000;
}

export function clearAccessToken(): void {
  accessToken = null;
  expiresAt = 0;
}

/** True while a live bearer token is available. Exported for tests. */
export function hasAccessToken(): boolean {
  return accessToken !== null && Date.now() < expiresAt - SKEW_MS;
}

export function currentAccessToken(): string | null {
  return hasAccessToken() ? accessToken : null;
}

/** Normalised error thrown by everything built on this client. */
export class ApiError extends Error {
  readonly code: string;
  readonly status: number;
  readonly details: NonNullable<ErrorEnvelope["error"]["details"]>;
  readonly fieldErrors: Record<string, string>;
  readonly requestId: string | null;

  constructor(init: {
    code: string;
    message: string;
    status: number;
    details?: ErrorEnvelope["error"]["details"];
    requestId?: string | null;
  }) {
    super(init.message);
    this.name = "ApiError";
    this.code = init.code;
    this.status = init.status;
    this.details = init.details ?? [];
    this.requestId = init.requestId ?? null;
    this.fieldErrors = Object.fromEntries(
      this.details
        .filter((d) => d.field && d.message)
        .map((d) => [d.field as string, d.message as string]),
    );
  }
}

/* ------------------------------------------------------------------ */
/* unauthenticated listeners                                            */
/* ------------------------------------------------------------------ */

type Listener = () => void;
const unauthorizedListeners = new Set<Listener>();

/** Called when the session is definitively gone; returns unsubscribe. */
export function onUnauthenticated(fn: Listener): () => void {
  unauthorizedListeners.add(fn);
  return () => unauthorizedListeners.delete(fn);
}

function notifyUnauthenticated(): void {
  for (const fn of [...unauthorizedListeners]) fn();
}

/* ------------------------------------------------------------------ */
/* single-flight refresh                                                */
/* ------------------------------------------------------------------ */

let refreshInFlight: Promise<boolean> | null = null;

function runRefresh(): Promise<boolean> {
  return (async (): Promise<boolean> => {
    try {
      // Bare axios: never runs through the interceptors below.
      const res = await axios.post<TokenResponse>(`${API_PREFIX}/auth/refresh`, null, {
        withCredentials: true,
        timeout: 15_000,
      });
      setAccessToken(res.data.access_token, res.data.expires_in);
      return true;
    } catch {
      clearAccessToken();
      return false;
    }
  })().finally(() => {
    refreshInFlight = null;
  });
}

export function tryRefresh(): Promise<boolean> {
  refreshInFlight ??= runRefresh();
  return refreshInFlight;
}

/* ------------------------------------------------------------------ */
/* error normalisation                                                  */
/* ------------------------------------------------------------------ */

function isEnvelope(value: unknown): value is ErrorEnvelope {
  return (
    typeof value === "object" &&
    value !== null &&
    typeof (value as ErrorEnvelope).error === "object" &&
    (value as ErrorEnvelope).error !== null &&
    typeof (value as ErrorEnvelope).error.code === "string"
  );
}

/** Convert anything (AxiosError, envelope, unknown) into an ApiError. */
export function toApiError(err: unknown): ApiError {
  if (err instanceof ApiError) return err;
  if (axios.isAxiosError(err)) {
    const ax = err as AxiosError<unknown>;
    const status = ax.response?.status ?? 0;
    const data = ax.response?.data;
    if (isEnvelope(data)) {
      return new ApiError({
        code: data.error.code,
        message: data.error.message,
        status,
        details: data.error.details,
        requestId: data.error.request_id ?? null,
      });
    }
    if (status === 0) {
      return new ApiError({
        code: "NETWORK",
        message: ax.message || "Network error",
        status: 0,
      });
    }
    return new ApiError({ code: "HTTP_ERROR", message: ax.message, status });
  }
  return new ApiError({
    code: "UNKNOWN",
    message: err instanceof Error ? err.message : String(err),
    status: 0,
  });
}

/* ------------------------------------------------------------------ */
/* instance                                                             */
/* ------------------------------------------------------------------ */

/** Paths whose 401s must not trigger the refresh loop (they own the session). */
const AUTH_PATHS = ["/auth/login", "/auth/refresh", "/auth/change-password"];

interface RetriableConfig extends AxiosRequestConfig {
  _retried?: boolean;
}

export const api = axios.create({
  baseURL: API_PREFIX,
  withCredentials: true,
  timeout: 15_000,
});

api.interceptors.request.use((config) => {
  const token = currentAccessToken();
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

api.interceptors.response.use(
  (response) => response,
  async (error: unknown) => {
    const ax = error as AxiosError<unknown>;
    const config = ax.config as RetriableConfig | undefined;
    const status = ax.response?.status;
    const url = config?.url ?? "";
    const isAuthCall = AUTH_PATHS.some((p) => url.includes(p));

    if (status === 401 && config && !config._retried && !isAuthCall) {
      const refreshed = await tryRefresh();
      if (refreshed) {
        config._retried = true;
        return api.request(config);
      }
      notifyUnauthenticated();
    }
    if (status === 401 && isAuthCall && url.includes("/auth/refresh")) {
      notifyUnauthenticated();
    }
    return Promise.reject(toApiError(ax));
  },
);
