import { expect, test } from "@playwright/test";

test("finds iPhone 17 without a space and offers an official price link", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("Search products").fill("iphone17");
  await page.getByRole("button", { name: "Compare prices" }).click();
  await expect(page.getByRole("status").first()).toHaveText("2 matching variants");
  await page.getByRole("link", { name: "View search results" }).click();
  await expect(page.getByRole("heading", { name: "Results for iphone17" })).toBeVisible();
  await expect(page.getByText("Total unavailable").last()).toBeVisible();
  const links = page.getByRole("link", { name: "Check price and stock at Apple India" });
  await expect(links).toHaveCount(2);
  await expect(links.first()).toHaveAttribute("href", /apple\.com\/in\/shop\/buy-iphone\/iphone-17/);
});

test("refreshes visible offers after a live feed loads", async ({ page }) => {
  await page.clock.install();
  let reads = 0;
  await page.route(/\/search\/stream\?/, route => {
    reads += 1;
    return route.fulfill({
      contentType: "application/x-ndjson",
      body: JSON.stringify({
        query: "Browse all", category: "electronics", partial: false,
        providers: [{ id: "test-feed", name: "Test feed", state: "verified", category: "electronics" }],
        products: [{
          id: "test-live-phone", name: "Feed Test Phone", variant: "128 GB", category: "electronics",
          offers: [{
            id: "test-feed:test-live-phone", product_id: "test-live-phone", provider: "test-feed",
            seller: "Test feed", source: "live", currency: "INR", total_minor: reads === 1 ? 200000 : 190000,
            availability: "in_stock", observed_at: "2026-01-01T00:00:00Z", stale: false,
          }],
        }],
      }) + "\n",
    });
  });
  await page.goto("/");
  const comparison = page.getByRole("complementary", { name: "Comparison preview" });
  await expect(comparison).toContainText("₹2,000");
  await expect(page.getByRole("status").first()).toHaveText("1 matching variant");
  await page.clock.fastForward(31_000);
  await expect(comparison).toContainText("₹1,900");
});

test("searches, opens a comparison, and calculates a basket", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "iPhone 15", exact: true }).click();
  await expect(page.getByRole("status").first()).toHaveText("2 matching variants");
  await page.getByRole("button", { name: "View comparison" }).first().click();
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByRole("heading", { name: "Price history" })).toBeVisible();
  await dialog.getByRole("button", { name: "Add to basket" }).click();
  await expect(dialog.getByRole("status").last()).toContainText("Product added");
  await dialog.getByRole("button", { name: "Close comparison" }).click();
  await page.getByRole("button", { name: "Basket (1)" }).click();
  await page.getByRole("button", { name: "Compare basket" }).click();
  await expect(page.getByText("Based on listed unit totals.", { exact: false })).toBeVisible();
});

test("creates an account, saves a variant, and deletes the account", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Sign in" }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("Username").fill("web-" + Date.now());
  await dialog.getByLabel("Password").fill("test-account-password");
  await dialog.getByRole("button", { name: "Create account" }).click();
  await expect(dialog).not.toBeVisible();
  await page.getByRole("button", { name: "View comparison" }).first().click();
  await dialog.getByLabel("Alert target").fill("45000");
  await dialog.getByRole("button", { name: "Save product" }).click();
  await expect(dialog.getByRole("status").last()).toHaveText("Product saved.");
  await dialog.getByRole("button", { name: "Close comparison" }).click();
  await page.getByRole("button", { name: "Saved", exact: true }).click();
  await expect(page.getByText("Alert at", { exact: false })).toBeVisible();
  await page.getByRole("button", { name: "Disable alerts" }).click();
  await expect(page.getByText("Alerts off", { exact: false })).toBeVisible();
  await page.getByRole("button", { name: /^web-/ }).click();
  page.once("dialog", prompt => prompt.accept());
  await dialog.getByRole("button", { name: "Delete account" }).click();
  await expect(page.getByText("Sign in to save products and set price alerts.")).toBeVisible();
});

for (const width of [320, 390, 768, 1024, 1440]) {
  test("keeps shopping controls visible at width " + width, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.goto("/");
    await expect(page.getByRole("button", { name: "Compare prices" })).toBeVisible();
    await expect(page.getByRole("button", { name: "View comparison" }).first()).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
  });
}

test("supports keyboard focus and escape from a comparison", async ({ page }) => {
  await page.goto("/");
  await page.keyboard.press("Tab");
  await expect(page.getByRole("link", { name: "Skip to content" })).toBeFocused();
  const compare = page.getByRole("button", { name: "View comparison" }).first();
  await compare.focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("dialog")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).not.toBeVisible();
  await expect(compare).toBeFocused();
});
