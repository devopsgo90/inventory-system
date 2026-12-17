import { chromium } from "@playwright/test";
import { readFileSync } from "node:fs";
const creds = JSON.parse(readFileSync("e2e/.e2e-creds.json", "utf8"));

// Loop the exact login flow N times in the SAME browser (like the runner's
// serial tests) with an in-page rAF heartbeat watcher.
const N = Number(process.argv[2] || 4);
const b = await chromium.launch();
for (let run = 1; run <= N; run++) {
  const ctx = await b.newContext({ viewport: { width: 1280, height: 720 } });
  const p = await ctx.newPage();
  await p.goto("http://127.0.0.1:8080/login");
  await p.locator('input[type="text"]').fill(creds.admin.username);
  await p.locator('input[type="password"]').fill(creds.admin.password);

  await p.evaluate(() => {
    window.__raf = { ticks: 0, last: performance.now(), deadSince: null };
    const loop = (t) => {
      const s = window.__raf;
      const gap = t - s.last;
      if (gap > 1000 && s.deadSince === null) s.deadSince = s.last;
      if (s.deadSince !== null && gap < 200) s.deadSince = null;
      s.ticks++; s.last = t;
      requestAnimationFrame(loop);
    };
    requestAnimationFrame(loop);
  });

  const t0 = Date.now();
  let clickResult = "ok";
  try {
    await p.getByRole("button", { name: "Masuk" }).click({ timeout: 15_000 });
  } catch (e) { clickResult = "CLICK-HUNG"; }
  const dt = Date.now() - t0;
  const raf = await p.evaluate(() => ({
    ticks: window.__raf.ticks,
    now: performance.now(),
    last: window.__raf.last,
    deadSince: window.__raf.deadSince,
    vis: document.visibilityState,
    anims: document.getAnimations().length,
  })).catch(() => null);
  console.log(`run ${run}: click ${clickResult} in ${dt}ms raf=${JSON.stringify(raf)}`);
  if (clickResult === "ok") {
    await p.waitForURL("http://127.0.0.1:8080/", { timeout: 10_000 }).catch(() => {});
  }
  await ctx.close();
}
await b.close();
