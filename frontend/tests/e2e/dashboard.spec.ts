import { expect, test } from "./fixtures";

const PAGES: [string, string][] = [
  ["/", "Overview"],
  ["/websites/", "My Websites"],
  ["/backlinks/", "Backlink Explorer"],
  ["/referring-domains/", "Referring Domains"],
  ["/competitors/", "Competitor Intelligence"],
  ["/backlink-gap/", "Backlink Gap"],
  ["/authority/", "Authority Monitor"],
  ["/forensics/", "Backlink Forensics"],
  ["/link-quality/", "Link Quality"],
  ["/opportunities/", "Opportunities"],
  ["/content/", "Content Recommendations"],
  ["/outreach/", "Outreach"],
  ["/reports/", "Reports"],
  ["/agents/", "Agent Activity"],
  ["/settings/", "Settings"],
];

test("overview loads in demo mode with KPIs and the demo banner", async ({ page }) => {
  await page.goto("/?mode=demo");
  await expect(page.getByRole("heading", { level: 1, name: "Overview" })).toBeVisible();
  await expect(page.getByTestId("demo-banner")).toContainText("DEMONSTRATION DATA — not real measurements");
  await expect(page.getByText("Known backlinks", { exact: true })).toBeVisible();
  await expect(page.getByTestId("sources-table")).toBeVisible();
});

test("live mode is the default, shows no demo banner and guides an empty dataset", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1, name: "Overview" })).toBeVisible();
  await expect(page.getByTestId("demo-banner")).toHaveCount(0);
  await expect(page.getByTestId("empty-state").first()).toContainText("No backlinks");
});

test("dataset switcher toggles the demo banner and persists the choice", async ({ page }) => {
  await page.goto("/");
  await page.getByTestId("mode-demo").click();
  await expect(page.getByTestId("demo-banner")).toBeVisible();
  await expect(page).toHaveURL(/mode=demo/);
  await page.goto("/websites/");
  await expect(page.getByTestId("demo-banner")).toBeVisible();
  await page.getByTestId("mode-live").click();
  await expect(page.getByTestId("demo-banner")).toHaveCount(0);
});

test('null proprietary metrics render as "Not available"', async ({ page }) => {
  await page.goto("/authority/?mode=demo");
  await expect(page.getByTestId("not-available").first()).toHaveText("Not available");
  // healthanswerhub has no imported Moz DA in the fixture
  const row = page.getByRole("row", { name: /healthanswerhub\.com/ });
  await expect(row.getByTestId("not-available").first()).toBeVisible();
});

test("backlink explorer filters by attribute and search", async ({ page }) => {
  await page.goto("/backlinks/?mode=demo");
  const count = page.getByTestId("row-count");
  await expect(count).toContainText("120 rows");
  await page.getByTestId("filter-rel").selectOption("nofollow");
  const filtered = Number((await count.textContent())!.split(" ")[0]);
  expect(filtered).toBeGreaterThan(0);
  expect(filtered).toBeLessThan(120);
  for (const badge of await page.getByTestId("table-row").locator("td:nth-child(5)").allTextContents()) {
    expect(badge.trim()).toBe("nofollow");
  }
  await page.getByTestId("filter-rel").selectOption("all");
  await page.getByTestId("search-input").fill("linkfarm");
  await expect(count).not.toContainText("120 rows");
  for (const d of await page.getByTestId("table-row").locator("td:first-child").allTextContents()) {
    expect(d).toContain("linkfarm");
  }
});

test("website selector scopes data", async ({ page }) => {
  await page.goto("/backlinks/?mode=demo");
  await expect(page.getByTestId("row-count")).toContainText("120 rows");
  await page.getByTestId("website-select").selectOption("collabnix");
  await expect(page.getByTestId("row-count")).toContainText("30 rows");
  await expect(page).toHaveURL(/site=collabnix/);
});

test("forensics renders the network graph svg, findings and limitations", async ({ page }) => {
  await page.goto("/forensics/?mode=demo");
  const graph = page.getByTestId("network-graph");
  await expect(graph.locator("svg").first()).toBeVisible();
  await expect(graph.locator('svg[role="img"] circle')).toHaveCount(7);
  await expect(graph.locator('line[data-verified="false"]')).toHaveCount(1);
  await expect(page.getByTestId("finding-card")).toHaveCount(2);
  await expect(page.getByTestId("limitations")).toBeVisible();
});

test("forensics shows the command for a domain without an investigation", async ({ page }) => {
  await page.goto("/forensics/?mode=demo");
  await page.getByTestId("forensics-domain-input").fill("unknown-site.org");
  await expect(page.getByTestId("no-investigation")).toContainText("bis forensics investigate unknown-site.org");
});

test("outreach drafts are locked without a session", async ({ page }) => {
  await page.goto("/outreach/?mode=demo");
  await expect(page.getByTestId("drafts-locked")).toContainText("Sign in at /admin/login");
});

test("reports render markdown", async ({ page }) => {
  await page.goto("/reports/?mode=demo");
  await expect(page.getByTestId("markdown")).toContainText("Recommended actions");
});

test("dark mode toggle applies the dark class", async ({ page }) => {
  await page.goto("/");
  await page.getByTestId("theme-toggle").click();
  await expect(page.locator("html")).toHaveClass(/dark/);
});

test("sidebar navigation reaches all 15 pages", async ({ page }) => {
  await page.goto("/?mode=demo");
  for (const [href, title] of PAGES) {
    await page.getByTestId("sidebar").getByRole("link", { name: title, exact: true }).click();
    await expect(page).toHaveURL(new RegExp(`${href.replace(/\//g, "\\/")}(\\?|$)`));
    await expect(page.getByRole("heading", { level: 1, name: title })).toBeVisible();
    await expect(page.getByText("Snapshot could not be loaded")).toHaveCount(0);
  }
});
