/**
 * Component tests (T-717): the Stock Out form posts with an idempotency
 * key that is stable across retries, surfaces per-line
 * INSUFFICIENT_STOCK details naming item + available stock (FR-TRX-04,
 * FR-TRX-09), and blocks incomplete grids client-side.
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { App as AntApp } from "antd";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AuthContext, type AuthValue } from "../auth/authContext";
import StockFormPage from "./StockFormPage";
import { t } from "../../lib/locale";

const apiGet = vi.fn();
const apiPost = vi.fn();

vi.mock("../../api/client", async (importOriginal) => {
  const mod = await importOriginal<typeof import("../../api/client")>();
  return {
    ...mod,
    api: {
      get: (...args: unknown[]) => apiGet(...args),
      post: (...args: unknown[]) => apiPost(...args),
      patch: vi.fn(),
      delete: vi.fn(),
    },
  };
});

const WAREHOUSE = {
  id: 7,
  code: "G1",
  name: "Gudang Utama",
  address: null,
  is_active: true,
};
const ITEM = {
  id: 42,
  sku: "BR-001",
  barcode: null,
  name: "Beras 5kg",
  description: null,
  category: { id: 1, name: "Sembako" },
  unit: "sack",
  min_stock: "5",
  is_active: true,
  total_stock: "10",
};

function authStub(): AuthValue {
  return {
    status: "authed",
    user: {
      id: 1,
      username: "tester",
      email: null,
      full_name: "Tester",
      role: { id: 1, name: "Admin" },
      permissions: [],
      must_change_password: false,
    },
    can: () => true,
    login: async () => {
      throw new Error("unused");
    },
    logout: async () => {},
    changePassword: async () => {},
    refreshUser: async () => {},
  };
}

function renderForm() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <AuthContext.Provider value={authStub()}>
      <QueryClientProvider client={qc}>
        <AntApp>
          <MemoryRouter>
            <StockFormPage kind="out" />
          </MemoryRouter>
        </AntApp>
      </QueryClientProvider>
    </AuthContext.Provider>,
  );
}

beforeEach(() => {
  apiGet.mockReset();
  apiPost.mockReset();
  apiGet.mockImplementation((url: string) => {
    if (url === "/warehouses") {
      return Promise.resolve({ data: { items: [WAREHOUSE], page: 1, page_size: 100, total: 1 } });
    }
    if (url === "/items") {
      return Promise.resolve({ data: { items: [ITEM], page: 1, page_size: 20, total: 1 } });
    }
    if (url === "/stock/availability") {
      return Promise.resolve({
        data: { item_id: 42, warehouse_id: 7, quantity: "10", unit: "sack" },
      });
    }
    return Promise.resolve({ data: { items: [], page: 1, page_size: 20, total: 0 } });
  });
});

async function fillOneLine() {
  // Pick the warehouse.
  fireEvent.mouseDown(screen.getByTestId("warehouse-select"));
  fireEvent.click(await screen.findByText("G1 — Gudang Utama"));
  // Pick the item via ItemSelect: open through the .ant-select root.
  const itemRoot = screen
    .getByText(t.itemSelect.placeholder)
    .closest(".ant-select") as Element;
  fireEvent.mouseDown(itemRoot);
  fireEvent.click(await screen.findByText("BR-001 — Beras 5kg"));
  // Quantity through the InputNumber's inner input.
  const qty = document.querySelector(".ant-input-number input");
  fireEvent.change(qty!, { target: { value: "5" } });
}

describe("StockFormPage (out)", () => {
  it("blocks submit client-side when the header/line is incomplete", async () => {
    renderForm();
    fireEvent.click(screen.getByTestId("post-button"));
    // Warehouse is required before any line check can even run.
    expect(await screen.findAllByText("Wajib diisi.")).not.toHaveLength(0);
    expect(apiPost).not.toHaveBeenCalled();
  });

  it(
    "posts with Idempotency-Key and a fixed-point quantity string",
    async () => {
      renderForm();
      await fillOneLine();
      apiPost.mockResolvedValue({
        data: { id: 99, transaction_no: "OUT-20261216-0001", lines: [] },
      });
      fireEvent.click(screen.getByTestId("post-button"));
      await waitFor(() => expect(apiPost).toHaveBeenCalledTimes(1));
      const [url, body, opts] = apiPost.mock.calls[0] as [
        string,
        Record<string, unknown>,
        { headers: Record<string, string> },
      ];
      expect(url).toBe("/transactions/stock-out");
      expect(body.warehouse_id).toBe(7);
      const lines = body.lines as { item_id: number; quantity: string }[];
      expect(lines[0].item_id).toBe(42);
      expect(lines[0].quantity).toBe("5");
      expect(opts.headers["Idempotency-Key"]).toMatch(
        /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/,
      );
    },
    30_000,
  );

  it(
    "reuses the same idempotency key across retries (FR-TRX-09)",
    async () => {
      renderForm();
      await fillOneLine();
      const { ApiError } = await import("../../api/client");
      apiPost
        .mockRejectedValueOnce(
          new ApiError({
            code: "INSUFFICIENT_STOCK",
            message: "Insufficient stock for one or more lines",
            status: 400,
            details: [
              {
                item_id: 42,
                sku: "BR-001",
                name: "Beras 5kg",
                requested: "5",
                available: "2",
              },
            ] as unknown as { field?: string; message?: string }[],
          }),
        )
        .mockResolvedValueOnce({ data: { id: 100, transaction_no: "X", lines: [] } });

      fireEvent.click(screen.getByTestId("post-button"));
      // FR-TRX-04: the alert names the item and the available quantity.
      const alert = await screen.findByTestId("short-alert", {}, { timeout: 5000 });
      expect(alert.textContent).toContain("Beras 5kg");
      expect(alert.textContent).toContain("2");

      // Let antd finish its loading→idle transition so the click lands.
      await new Promise((r) => setTimeout(r, 350));
      const btn2 = await screen.findByTestId("post-button");
      fireEvent.click(btn2);
      await waitFor(() => expect(apiPost).toHaveBeenCalledTimes(2), { timeout: 5000 });
      const key1 = (apiPost.mock.calls[0][2] as { headers: Record<string, string> }).headers[
        "Idempotency-Key"
      ];
      const key2 = (apiPost.mock.calls[1][2] as { headers: Record<string, string> }).headers[
        "Idempotency-Key"
      ];
      expect(key2).toBe(key1);
    },
    30_000,
  );
});
