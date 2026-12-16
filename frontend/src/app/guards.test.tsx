/**
 * Unit tests for route guards (T-610): authentication redirect, the
 * permission gate (403), and the forced password-change redirect.
 */
import { render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { describe, expect, it } from "vitest";
import { RequireAuth, RequirePasswordChange, RequirePermission } from "./guards";
import { AuthContext, type AuthValue } from "../features/auth/authContext";
import { t } from "../lib/locale";

function authStub(overrides: Partial<AuthValue> = {}): AuthValue {
  return {
    status: "authed",
    user: {
      id: 1,
      username: "tester",
      email: null,
      full_name: "Tester",
      role: { id: 1, name: "Admin" },
      permissions: ["item:view"],
      must_change_password: false,
    },
    can: (perm) => (overrides.user?.permissions ?? ["item:view"]).includes(perm),
    login: async () => {
      throw new Error("not used");
    },
    logout: async () => {},
    changePassword: async () => {},
    refreshUser: async () => {},
    ...overrides,
  };
}

function renderGuarded(auth: AuthValue, ui: React.ReactNode, path = "/") {
  return render(
    <AuthContext.Provider value={auth}>
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route path="/login" element={<div>login-page</div>} />
          <Route path="/change-password" element={<div>change-password-page</div>} />
          <Route element={ui}>
            <Route path="/secret" element={<div>secret-content</div>} />
            <Route path="/" element={<div>home-content</div>} />
          </Route>
        </Routes>
      </MemoryRouter>
    </AuthContext.Provider>,
  );
}

describe("RequireAuth", () => {
  it("shows a loading state while bootstrapping", () => {
    renderGuarded(authStub({ status: "loading" }), <RequireAuth />);
    expect(screen.queryByText("home-content")).toBeNull();
    expect(screen.queryByText("login-page")).toBeNull();
  });

  it("redirects anonymous sessions to /login", () => {
    renderGuarded(authStub({ status: "anon", user: null }), <RequireAuth />, "/secret");
    expect(screen.getByText("login-page")).toBeTruthy();
  });

  it("renders children for an authenticated session", () => {
    renderGuarded(authStub(), <RequireAuth />);
    expect(screen.getByText("home-content")).toBeTruthy();
  });
});

describe("RequirePermission", () => {
  it("passes through when the permission is held", () => {
    renderGuarded(authStub(), <RequirePermission code="item:view" />);
    expect(screen.getByText("home-content")).toBeTruthy();
  });

  it("renders the 403 page without the permission", () => {
    renderGuarded(authStub(), <RequirePermission code="user:manage" />);
    expect(screen.getByText(t.pages.forbiddenTitle)).toBeTruthy();
  });
});

describe("RequirePasswordChange", () => {
  it("parks users flagged for a forced change on /change-password", () => {
    const auth = authStub({
      user: {
        id: 1,
        username: "tester",
        email: null,
        full_name: "Tester",
        role: { id: 1, name: "Admin" },
        permissions: [],
        must_change_password: true,
      },
    });
    renderGuarded(auth, <RequirePasswordChange />, "/");
    expect(screen.getByText("change-password-page")).toBeTruthy();
  });

  it("lets regular users through", () => {
    renderGuarded(authStub(), <RequirePasswordChange />);
    expect(screen.getByText("home-content")).toBeTruthy();
  });
});
