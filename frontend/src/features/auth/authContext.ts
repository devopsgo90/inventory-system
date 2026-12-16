/**
 * Auth context object + hook, kept separate from the provider component so
 * fast-refresh only ever sees components in AuthProvider.tsx.
 */
import { createContext, useContext } from "react";
import type { UserProfile } from "../../api/types";

export type AuthStatus = "loading" | "authed" | "anon";

export interface AuthValue {
  status: AuthStatus;
  user: UserProfile | null;
  can: (permission: string) => boolean;
  login: (username: string, password: string) => Promise<UserProfile>;
  logout: () => Promise<void>;
  changePassword: (currentPassword: string, newPassword: string) => Promise<void>;
  refreshUser: () => Promise<void>;
}

export const AuthContext = createContext<AuthValue | null>(null);

export function useAuth(): AuthValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside <AuthProvider>");
  return ctx;
}
