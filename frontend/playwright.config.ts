import { defineConfig } from "@playwright/test";

// T-801: E2E against the already-running compose stack on :8080.
// No webServer — the stack is expected to be up (`docker compose ps`).
// Credentials: run `bash e2e/setup-user.sh` once before first use.
export default defineConfig({
  testDir: "./e2e",
  timeout: 60_000,
  // One automatic retry absorbs proxy rate-limit flake (auth zone 10r/m is
  // shared by every login/logout/deep-link bootstrap in this serial suite).
  retries: 1,
  fullyParallel: false,
  workers: 1,
  reporter: [["list"], ["html", { open: "never" }]],
  use: {
    baseURL: "http://127.0.0.1:8080",
    headless: true,
    // On this WSL host the trace screencast (Page.startScreencast, jpeg)
    // intermittently wedges the renderer's compositor: rAF stops firing and
    // captureScreenshot never returns, so click's element-stability poller
    // hangs forever. Keep trace DOM snapshots but disable its screenshots.
    trace: { mode: "retain-on-failure", screenshots: false },
    screenshot: "only-on-failure",
    // WSL pitfall: detached/background shells inherit DISPLAY +
    // LIBGL_ALWAYS_INDIRECT from WSLg's X forwarding. Chromium then binds
    // its frame scheduler to that half-dead X path: rAF never fires,
    // captureScreenshot never returns, and Playwright's element-stability
    // poller hangs every click. Launch the browser WITHOUT those vars;
    // this was the one thing that fixed it (verified 2026-12-17).
    launchOptions: {
      env: Object.fromEntries(
        Object.entries(process.env).filter(
          ([k]) => k !== "DISPLAY" && k !== "LIBGL_ALWAYS_INDIRECT",
        ),
      ),
    },
  },
  projects: [{ name: "chromium", use: { browserName: "chromium" } }],
});
