/**
 * T-801 — Playwright E2E suite for REQUIREMENTS §9 flows, run against the
 * live compose stack at :8080 (dev DB seeded with demo + volume data).
 *
 * Prereq: `bash e2e/setup-user.sh` (creates e2e-admin/e2e-viewer and the
 * gitignored .e2e-creds.json this file reads).
 *
 * Auth mechanics drive the shape of these tests: the access token lives in
 * JS memory only and the refresh cookie rotates per use, so we navigate
 * IN-APP (sidebar/menu clicks) after a fresh /login page load and never
 * hard-reload right after logging in. The one deliberate full reload is the
 * deep-link 403 check for the viewer, done after the SPA has bootstrapped.
 */
import { expect, test, type Locator, type Page } from "@playwright/test";
import { readFileSync } from "node:fs";

interface Cred {
  username: string;
  password: string;
}
const creds = JSON.parse(
  readFileSync(new URL(".e2e-creds.json", import.meta.url), "utf8"),
) as { admin: Cred; viewer: Cred };

// Unique identifiers for the data this run creates.
const ts = Date.now() % 100000;
const catCode = `E2E${ts}`;
const catName = `E2E Kategori ${ts}`;
const sku = `E2E-SKU-${ts}`;
const itemName = `E2E Barang ${ts}`;
const voidReason = `Pembatalan uji E2E ${ts}`;

// Shared between the serial tests (stock-out id/no for the void flow).
let stockOutNo = "";

test.describe.configure({ mode: "serial" });
// This host renders the volume-data dashboard in long tasks; the default
// 5s expect timeout races post-login re-renders. Give assertions room —
// the per-test 60s timeout still caps everything.
expect.configure({ timeout: 20_000 });

/* ------------------------------------------------------------------ */
/* helpers                                                            */
/* ------------------------------------------------------------------ */

const sidebar = (page: Page): Locator => page.locator(".ant-menu");

/** Click a sidebar entry by its exact Indonesian label. */
async function goMenu(page: Page, label: string): Promise<void> {
  await sidebar(page).getByText(label, { exact: true }).click();
}

/**
 * Click an option in the currently open antd Select dropdown.
 * Closed/closing dropdowns stay mounted briefly, so scope to a non-hidden
 * dropdown and match option text.
 */
function dropdown(page: Page): Locator {
  return page.locator(".ant-select-dropdown:not(.ant-select-dropdown-hidden)");
}

async function pickOption(page: Page, text: string): Promise<void> {
  await dropdown(page).locator(".ant-select-item-option", { hasText: text }).first().click();
}

async function pickFirstOption(page: Page): Promise<void> {
  await dropdown(page).locator(".ant-select-item-option").first().click();
}

/** label → input inside the plain-CSS rhf-field shell used app-wide. */
function fieldInput(root: Locator, label: string): Locator {
  return root.locator("label.rhf-field").filter({ hasText: label }).locator("input").first();
}

async function login(page: Page, who: "admin" | "viewer"): Promise<void> {
  const cred = creds[who];
  await page.goto("/login");
  await expect(page.locator('input[type="text"]')).toBeVisible();
  // /api/v1/auth is rate-limited at the proxy (10r/m burst 5); a cold burst
  // surfaces as a generic server error on the login card — cool down, retry.
  for (let attempt = 0; attempt < 4; attempt++) {
    await page.locator('input[type="text"]').fill(cred.username);
    await page.locator('input[type="password"]').fill(cred.password);
    await page.getByRole("button", { name: "Masuk" }).click();
    const ok = await page
      .waitForURL("http://127.0.0.1:8080/", { timeout: 10_000 })
      .then(() => true)
      .catch(() => false);
    if (ok) break;
    // /api/v1/auth/* is 10r/m burst 5 at the proxy: a throttled login POST
    // (503) needs a cooldown longer than the ~6s refill tick, not 8s.
    await page.waitForTimeout(12_000);
  }
  await expect(page).toHaveURL("http://127.0.0.1:8080/");
  await expect(sidebar(page).getByText("Dasbor", { exact: true })).toBeVisible();
}

/** antd Dropdown defaults to hover trigger: hover the user chip, click Keluar. */
async function logout(page: Page): Promise<void> {
  const chip = page.locator("header").getByText(/^E2E /);
  await chip.hover();
  const keluar = page
    .locator(".ant-dropdown:visible")
    .getByText("Keluar", { exact: true });
  const opened = await keluar
    .waitFor({ state: "visible", timeout: 2000 })
    .then(() => true)
    .catch(() => false);
  if (!opened) {
    // Header re-renders (LowStockBadge arriving) can shift the chip a beat
    // after hover and cancel the trigger's mouseEnterDelay. A bubbling
    // mouseover dispatched to the React root synthesises mouseenter without
    // any pointer geometry, so the dropdown opens deterministically.
    await chip.evaluate((el) =>
      el.dispatchEvent(new MouseEvent("mouseover", { bubbles: true })),
    );
    await keluar.waitFor();
  }
  // Programmatic click (see above): a mouse path across the gap re-cancels
  // the hover; the delegated React handler only needs the DOM click.
  await keluar.evaluate((el) => (el as HTMLElement).click());
  await expect(page).toHaveURL(/\/login$/);
}

/** Fill the shared stock form (warehouse, item by SKU, quantity). */
async function fillStockForm(page: Page, qty: string): Promise<void> {
  await page.locator('[data-testid="warehouse-select"]').click();
  await pickFirstOption(page);

  const itemSelect = page.locator(".ant-select").filter({ hasText: "Cari barang" }).first();
  await itemSelect.click();
  await page.keyboard.type(sku, { delay: 30 });
  await pickOption(page, sku);

  await page.locator('[data-testid="line-grid"] .ant-input-number input').fill(qty);
}

async function postStockForm(page: Page): Promise<void> {
  await page.locator('[data-testid="post-button"]').click();
}

/* ------------------------------------------------------------------ */
/* flows                                                              */
/* ------------------------------------------------------------------ */

test("login as e2e-admin reveals the admin sidebar", async ({ page }) => {
  await login(page, "admin");
  await expect(sidebar(page).getByText("Log Audit", { exact: true })).toBeVisible();
});

test("create category through the /categories modal", async ({ page }) => {
  await login(page, "admin");
  await goMenu(page, "Kategori");
  await expect(page.getByRole("heading", { name: "Kategori", exact: true })).toBeVisible();

  await page.getByRole("button", { name: "Tambah Kategori" }).click();
  const modal = page.locator(".ant-modal-container");
  await expect(modal.getByText("Tambah Kategori")).toBeVisible();
  await fieldInput(modal, "Kode").fill(catCode);
  await fieldInput(modal, "Nama").fill(catName);
  await modal.getByRole("button", { name: "Simpan" }).click();

  const row = page
    .locator(".ant-table-tbody .ant-table-row")
    .filter({ hasText: catCode });
  await expect(row).toBeVisible({ timeout: 15_000 });
});

test("create item in the new category via /items/new", async ({ page }) => {
  await login(page, "admin");
  await goMenu(page, "Barang");
  await page.getByRole("link", { name: "Tambah Barang" }).click();
  await expect(page).toHaveURL(/\/items\/new$/);

  const form = page.locator('[data-testid="item-form"]');
  await fieldInput(form, "SKU").fill(sku);
  await fieldInput(form, "Nama").fill(itemName);
  // Type to filter: the select virtualises its list, so an option outside
  // the render window is absent from the DOM until the search narrows it.
  const catSelect = form
    .locator(".rhf-field")
    .filter({ hasText: "Kategori" })
    .locator(".ant-select");
  await catSelect.click();
  await page.keyboard.type(catCode, { delay: 20 });
  await pickOption(page, catCode);
  await fieldInput(form, "Satuan").fill("pcs");
  await form.locator(".ant-input-number input").fill("5");
  await form.getByRole("button", { name: "Simpan" }).click();

  await expect(page).toHaveURL(/\/items\/\d+$/, { timeout: 15_000 });
  await expect(page.getByText(sku).first()).toBeVisible();
});

test("stock-in posts an IN transaction", async ({ page }) => {
  await login(page, "admin");
  await goMenu(page, "Penerimaan");
  await expect(page).toHaveURL(/\/stock-in\/new$/);
  await fillStockForm(page, "10");
  await postStockForm(page);

  await expect(page).toHaveURL(/\/transactions\/\d+$/, { timeout: 15_000 });
  await expect(page.getByText(/^IN-/)).toBeVisible();
  await expect(page.getByText("Terekam", { exact: true })).toBeVisible();
});

test("stock-out shows availability and posts an OUT transaction", async ({ page }) => {
  await login(page, "admin");
  await goMenu(page, "Pengeluaran");
  await expect(page).toHaveURL(/\/stock-out\/new$/);
  await page.locator('[data-testid="warehouse-select"]').click();
  await pickFirstOption(page);
  const itemSelect = page.locator(".ant-select").filter({ hasText: "Cari barang" }).first();
  await itemSelect.click();
  await page.keyboard.type(sku, { delay: 30 });
  await pickOption(page, sku);

  // FR-TRX-10: available stock per line — 10 units came in earlier.
  await expect(page.getByText(/Tersedia:\s*10/)).toBeVisible({ timeout: 15_000 });
  await page.locator('[data-testid="line-grid"] .ant-input-number input').fill("3");
  await postStockForm(page);

  await expect(page).toHaveURL(/\/transactions\/\d+$/, { timeout: 15_000 });
  await expect(page.getByText(/^OUT-/)).toBeVisible();
  await expect(page.getByText("Terekam", { exact: true })).toBeVisible();
  stockOutNo = (await page.getByRole("heading", { level: 3 }).first().innerText()).trim();
});

test("stock-out beyond available is blocked with a Tersedia alert", async ({
  page,
  request,
}) => {
  // This test performs its own API logins in addition to the UI one; the
  // proxy's auth rate limit (10r/m burst 5) is shared across the serial
  // suite, so give the bucket time to refill (mirrors login() above).
  test.setTimeout(120_000);
  await login(page, "admin");
  await goMenu(page, "Pengeluaran");
  await fillStockForm(page, "1"); // pick item first so availability loads
  const availText = await page.getByText(/Tersedia:\s*\d+/).first().innerText();
  const available = Number(availText.match(/Tersedia:\s*(\d+)/)?.[1] ?? "0");
  expect(available).toBeGreaterThan(0);

  // FR-TRX-04 is a server-side race guard: the line input itself clamps to
  // the available quantity (QuantityInput max), so an over-quantity can only
  // reach the backend by racing another writer. Post the whole balance away
  // via the API while this form (qty 1) is still open, then submit it.
  let loginRes = await request.post("/api/v1/auth/login", {
    data: { username: creds.admin.username, password: creds.admin.password },
  });
  for (let attempt = 0; attempt < 3 && !loginRes.ok(); attempt++) {
    await new Promise((r) => setTimeout(r, 15_000));
    loginRes = await request.post("/api/v1/auth/login", {
      data: { username: creds.admin.username, password: creds.admin.password },
    });
  }
  expect(loginRes.ok()).toBeTruthy();
  const token = String((await loginRes.json()).access_token);
  const headers = { Authorization: `Bearer ${token}` };
  const itemsRes = await request.get("/api/v1/items", {
    params: { search: sku },
    headers,
  });
  const itemId = Number((await itemsRes.json()).items[0].id);
  const whRes = await request.get("/api/v1/warehouses", { headers });
  const warehouseId = Number((await whRes.json()).items[0].id);
  const todayWib = new Date(Date.now() + 7 * 3_600_000)
    .toISOString()
    .slice(0, 10);
  const drain = await request.post("/api/v1/transactions/stock-out", {
    headers,
    data: {
      warehouse_id: warehouseId,
      transaction_date: todayWib,
      lines: [{ item_id: itemId, quantity: available }],
      notes: "E2E race drain",
    },
  });
  expect(drain.status()).toBe(201);

  await postStockForm(page);
  const alert = page.locator('[data-testid="short-alert"]');
  await expect(alert).toBeVisible({ timeout: 15_000 });
  await expect(alert).toContainText("Gagal menyimpan");
  await expect(alert).toContainText("Tersedia");
});

test("void the stock-out transaction with a mandatory reason", async ({ page }) => {
  test.info().annotations.push({ type: "flow", description: `voids ${stockOutNo}` });
  await login(page, "admin");
  await goMenu(page, "Transaksi");
  const search = page.locator('input[placeholder^="No. Referensi"]').first();
  await search.fill(stockOutNo);
  await search.press("Enter");
  await page.getByRole("link", { name: stockOutNo, exact: true }).first().click();
  await expect(page.getByRole("heading", { name: stockOutNo, exact: true })).toBeVisible();

  // PageHeader button opens the modal; both share the label, first() is the
  // header button (renders before the modal in DOM order).
  await page.getByRole("button", { name: "Batalkan Transaksi" }).first().click();
  const modal = page.locator(".ant-modal-container");
  await expect(modal.getByText("Alasan pembatalan (wajib)")).toBeVisible();
  await modal.locator("textarea").fill(voidReason);
  await modal.getByRole("button", { name: "Batalkan Transaksi" }).click();

  await expect(page.getByText("Dibatalkan").first()).toBeVisible({ timeout: 15_000 });
  await expect(page.getByText(voidReason)).toBeVisible();
});

test("low-stock page lists at least one row", async ({ page }) => {
  await login(page, "admin");
  await goMenu(page, "Stok Minimum");
  await expect(page.getByRole("heading", { name: "Stok Minimum & Habis" })).toBeVisible();
  await expect(page.locator(".ant-table-tbody .ant-table-row").first()).toBeVisible({
    timeout: 15_000,
  });
});

test("export items downloads an .xlsx file", async ({ page }) => {
  await login(page, "admin");
  await goMenu(page, "Barang");
  const downloadPromise = page.waitForEvent("download", { timeout: 30_000 });
  await page.getByRole("button", { name: "Ekspor Excel" }).click();
  const download = await downloadPromise;
  expect(download.suggestedFilename().toLowerCase()).toMatch(/\.xlsx$/);
});

test("viewer is denied /items/new and never sees the Users menu", async ({ page }) => {
  await login(page, "admin");
  await logout(page);
  await login(page, "viewer");

  // Deep link after the viewer app has bootstrapped; the guard renders 403.
  // Wait for network quiescence first: an /auth/refresh still in flight at
  // reload time rotates the cookie server-side while the Set-Cookie response
  // is discarded with the page — the new bootstrap then replays the consumed
  // token, the server revokes the family, and the guard bounces to /login.
  // (A 503 from the proxy's auth rate limit can also bounce — cooldown+retry.)
  let denied = false;
  for (let attempt = 0; attempt < 2 && !denied; attempt++) {
    await page.waitForLoadState("networkidle");
    await page.waitForTimeout(1500);
    await page.goto("/items/new");
    denied = await page
      .getByText("Akses ditolak")
      .waitFor({ timeout: 8000 })
      .then(() => true)
      .catch(() => false);
    if (!denied) {
      // Bounced to /login with state.from=/items/new: re-authenticate in
      // place — the post-login redirect returns straight to the deep link.
      await page.waitForTimeout(8000); // auth rate-limit cooldown
      await page.locator('input[type="text"]').fill(creds.viewer.username);
      await page.locator('input[type="password"]').fill(creds.viewer.password);
      await page.getByRole("button", { name: "Masuk" }).click();
    }
  }
  await expect(page.getByText("Akses ditolak")).toBeVisible({ timeout: 10_000 });
  await expect(sidebar(page).getByText("Pengguna", { exact: true })).toHaveCount(0);
});

test("logout of the viewer returns to the login page", async ({ page }) => {
  await login(page, "viewer");
  await logout(page);
  await expect(page.locator('input[type="text"]')).toBeVisible();
});
