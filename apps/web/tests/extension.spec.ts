import { readFile } from "node:fs/promises";
import { resolve } from "node:path";
import { expect, test } from "@playwright/test";

test("Chromium popup searches the local API on form submission", async ({ page }) => {
  const manifest = JSON.parse(await readFile(resolve("../extension/manifest.json"), "utf8"));
  expect(manifest.manifest_version).toBe(3);
  expect(manifest.content_scripts).toBeUndefined();
  expect(manifest.permissions).toBeUndefined();
  const files: Record<string, string> = {
    "popup.html": "text/html", "popup.css": "text/css", "popup.js": "text/javascript",
  };
  await page.route("**/extension-popup/*", async route => {
    const path = new URL(route.request().url()).pathname.split("/").at(-1) ?? "";
    if (!Object.hasOwn(files, path)) return route.abort();
    return route.fulfill({
      contentType: files[path],
      body: await readFile(resolve("../extension", path), "utf8"),
    });
  });
  await page.route(/^http:\/\/localhost:8000\/search\?/, async route => {
    const requested = new URL(route.request().url());
    const api = process.env.SCRAPEIT_WEB_URL ? new URL("/api", process.env.SCRAPEIT_WEB_URL).href : "http://127.0.0.1:8000";
    const response = await page.request.get(api + requested.pathname + requested.search);
    // The HTML harness lacks extension host permissions. Carry the actual API response into the popup.
    await route.fulfill({ response, headers: { ...response.headers(), "access-control-allow-origin": "*" } });
  });
  await page.goto("/extension-popup/popup.html");
  await page.getByLabel("Product name").fill("iPhone 15");
  await page.getByRole("button", { name: "Compare" }).click();
  await expect(page.getByRole("status")).toContainText("2 matching variants");
  await expect(page.getByRole("listitem")).toHaveCount(2);
  await expect(page.getByRole("listitem").first()).toContainText("Demo");
});
