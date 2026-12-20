import { test as base, expect } from "@playwright/test";
import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";

/**
 * Serves /data/** and /reports/** from tests/fixtures so tests are deterministic
 * regardless of what the engine has exported into public/data.
 * Regenerate fixtures with: node scripts/make-fixture.mjs
 */
const FIXTURES = join(__dirname, "..", "fixtures");

export const test = base.extend({
  page: async ({ page }, use) => {
    // Only data/report *files* (with an extension) — not the /reports/ page itself.
    const isFixtureUrl = (u: URL) => /^\/(data|reports)\/.+\.[a-z0-9]+$/i.test(u.pathname);
    await page.route(isFixtureUrl, async (route) => {
      const url = new URL(route.request().url());
      const rel = url.pathname.startsWith("/data/") ? join("data", url.pathname.slice(6)) : join("reports", url.pathname.slice(9));
      const file = join(FIXTURES, rel);
      if (url.pathname.startsWith("/data/private/")) {
        // Emulate the Cloudflare auth middleware: private data needs a session.
        await route.fulfill({ status: 401, contentType: "application/json", body: '{"error":"authentication required"}' });
        return;
      }
      if (!file.startsWith(FIXTURES) || !existsSync(file)) {
        await route.fulfill({ status: 404, body: "not found" });
        return;
      }
      await route.fulfill({
        status: 200,
        contentType: file.endsWith(".json") ? "application/json" : "text/markdown",
        body: readFileSync(file),
      });
    });
    await use(page);
  },
});

export { expect };
