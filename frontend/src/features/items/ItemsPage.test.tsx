/**
 * Component tests (T-717): permission-dependent rendering. The items
 * screen must hide create/edit/export affordances when the user lacks
 * item:manage / report:export, and show them when granted.
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { App as AntApp } from "antd";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AuthContext, type AuthValue } from "../auth/authContext";
import ItemsPage from "./ItemsPage";
import { t } from "../../lib/locale";

const apiGet = vi.fn();

vi.mock("../../api/client", async (importOriginal) => {
  const mod = await importOriginal<typeof import("../../api/client")>();
  return { ...mod, api: { ...mod.api, get: (...a: unknown[]) => apiGet(...a) } };
});

function authWith(permissions: string[]): AuthValue {
  return {
    status: "authed",
    user: {
      id: 1,
      username: "tester",
      email: null,
      full_name: "Tester",
      role: { id: 2, name: "Staff" },
      permissions,
      must_change_password: false,
    },
    can: (perm) => permissions.includes(perm),
    login: async () => {
      throw new Error("unused");
    },
    logout: async () => {},
    changePassword: async () => {},
    refreshUser: async () => {},
  };
}

function renderPage(permissions: string[]) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <AuthContext.Provider value={authWith(permissions)}>
      <QueryClientProvider client={qc}>
        <AntApp>
          <MemoryRouter initialEntries={["/items"]}>
            <ItemsPage />
          </MemoryRouter>
        </AntApp>
      </QueryClientProvider>
    </AuthContext.Provider>,
  );
}

beforeEach(() => {
  apiGet.mockReset();
  apiGet.mockResolvedValue({
    data: { items: [], page: 1, page_size: 20, total: 0 },
  });
});

describe("ItemsPage permission rendering", () => {
  it("hides management affordances for view-only users", async () => {
    renderPage(["item:view"]);
    // Anchor on the async-mounted table header first (rc-table measures in
    // an effect; under parallel load the sync query could run too early).
    expect((await screen.findAllByText(t.item.sku)).length).toBeGreaterThan(0);
    expect(screen.queryByText(t.item.new)).toBeNull();
    expect(screen.queryByText(t.export.button)).toBeNull();
    expect(screen.queryByText(t.common.actions)).toBeNull();
  });

  it("shows create/export/edit affordances when granted", async () => {
    renderPage(["item:view", "item:manage", "report:export", "category:view"]);
    expect((await screen.findAllByText(t.item.sku)).length).toBeGreaterThan(0);
    expect(screen.getByText(t.item.new)).toBeTruthy();
    expect(screen.getByText(t.export.button)).toBeTruthy();
    expect(screen.getAllByText(t.common.actions).length).toBeGreaterThan(0);
  });
});
