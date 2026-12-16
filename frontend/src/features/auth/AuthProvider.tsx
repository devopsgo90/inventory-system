/**
 * AuthProvider (T-604): current user, permissions, `can()`, login,
 * logout, change-password, forced-change gate. The access token lives in
 * the client module (memory only); this context owns the user profile.
 *
 * Bootstrap: on mount we try GET /auth/me — a 401 makes the interceptor
 * attempt one cookie refresh first, so a page reload restores the session
 * without a login round-trip.
 */
import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react";
import {
  ApiError,
  api,
  clearAccessToken,
  onUnauthenticated,
  setAccessToken,
} from "../../api/client";
import type { LoginResponse, TokenResponse, UserProfile } from "../../api/types";
import { AuthContext, type AuthStatus, type AuthValue } from "./authContext";

export function AuthProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<AuthStatus>("loading");
  const [user, setUser] = useState<UserProfile | null>(null);

  useEffect(() => {
    let cancelled = false;
    const unsubscribe = onUnauthenticated(() => {
      setUser(null);
      setStatus("anon");
    });
    api
      .get<UserProfile>("/auth/me")
      .then((res) => {
        if (cancelled) return;
        setUser(res.data);
        setStatus("authed");
      })
      .catch(() => {
        if (!cancelled) {
          clearAccessToken();
          setUser(null);
          setStatus("anon");
        }
      });
    return () => {
      cancelled = true;
      unsubscribe();
    };
  }, []);

  const login = useCallback(async (username: string, password: string) => {
    const res = await api.post<LoginResponse>("/auth/login", {
      username,
      password,
    });
    setAccessToken(res.data.access_token, res.data.expires_in);
    setUser(res.data.user);
    setStatus("authed");
    return res.data.user;
  }, []);

  const logout = useCallback(async () => {
    try {
      await api.post("/auth/logout");
    } catch (err) {
      // A dead session logging out is a no-op; anything else is surfaced.
      if (!(err instanceof ApiError) || err.status !== 401) throw err;
    } finally {
      clearAccessToken();
      setUser(null);
      setStatus("anon");
    }
  }, []);

  const changePassword = useCallback(
    async (currentPassword: string, newPassword: string) => {
      const res = await api.post<TokenResponse>("/auth/change-password", {
        current_password: currentPassword,
        new_password: newPassword,
      });
      setAccessToken(res.data.access_token, res.data.expires_in);
      const me = await api.get<UserProfile>("/auth/me");
      setUser(me.data);
    },
    [],
  );

  const refreshUser = useCallback(async () => {
    const res = await api.get<UserProfile>("/auth/me");
    setUser(res.data);
  }, []);

  const can = useCallback(
    (permission: string) => user?.permissions.includes(permission) ?? false,
    [user],
  );

  const value = useMemo<AuthValue>(
    () => ({ status, user, can, login, logout, changePassword, refreshUser }),
    [status, user, can, login, logout, changePassword, refreshUser],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
