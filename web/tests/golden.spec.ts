import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";
import { readFile } from "node:fs/promises";
import { resolve } from "node:path";

const fixtures = resolve("../fixtures/golden");
const files = ["current_lending", "current_risk", "fx", "limits", "mapping", "prior_lending", "prior_risk"];

test("uploads a fresh run, inspects evidence, publishes a correction and downloads the pack", async ({ page }, info) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "No runs yet" })).toBeVisible();
  await page.getByRole("button", { name: "Start a new run" }).click();
  await page.getByLabel("Prior date").fill("2026-12-03");
  await page.getByLabel("As-of date").fill("2026-12-04");
  await page.getByLabel("CSV files").setInputFiles(files.map(file => resolve(fixtures, file + ".csv")));
  await page.getByRole("button", { name: "Reconcile inputs" }).click();

  await expect(page.getByRole("heading", { name: "Data validation required before sign-off" })).toBeVisible();
  await expect(page.getByText("128.00", { exact: true })).toBeVisible();
  await expect(page.getByText("Provisional exposure", { exact: true })).toBeVisible();
  await page.screenshot({ path: info.outputPath("desktop-overview.png"), fullPage: true });
  expect((await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa"]).analyze()).violations).toEqual([]);

  await page.getByRole("link", { name: "Inspect exceptions" }).click();
  await page.getByRole("button", { name: "Facility D", exact: true }).click();
  const evidence = page.getByRole("complementary", { name: "Facility D" });
  await expect(evidence.getByText("R-C-044", { exact: true })).toBeVisible();
  await expect(evidence.getByText("Incorrect source FX rate", { exact: true })).toBeVisible();
  await expect(evidence.getByText("1.25000000 · 2026-12-04")).toHaveCount(2);
  await page.screenshot({ path: info.outputPath("desktop-evidence.png"), fullPage: true });

  await page.getByRole("button", { name: "Attach correction" }).click();
  await page.getByLabel("Correction reason").fill("Removed duplicate and corrected effective FX.");
  await page.getByLabel("CSV files").setInputFiles(resolve(fixtures, "correction/current_risk.csv"));
  await page.getByRole("button", { name: "Publish correction" }).click();
  await expect(page.getByRole("heading", { name: "Exposure exceeds the effective policy limit" })).toBeVisible();
  await expect(page.getByText("105.00%", { exact: true })).toBeVisible();

  await page.getByRole("link", { name: "Movements & limits" }).click();
  await expect(page.getByText("FX translation", { exact: true })).toBeVisible();
  await expect(page.getByText("+5.00", { exact: true }).first()).toBeVisible();
  await page.getByRole("link", { name: "Run history" }).click();
  await expect(page.getByRole("heading", { name: "Original run" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Corrected run" })).toBeVisible();
  await page.getByRole("button", { name: "Record review" }).click();
  await page.getByLabel("Review note").fill("Demo decision: refer the confirmed breach to the credit risk owner.");
  await page.getByRole("button", { name: "Save review" }).click();
  await expect(page.getByText("Demo review recorded.")).toBeVisible();
  await expect(page.getByText("Demo decision: refer the confirmed breach to the credit risk owner.")).toBeVisible();
  await page.getByRole("link", { name: "Exports", exact: true }).click();
  for (const [format, signature] of [["PDF", "%PDF-"], ["XLSX", "PK"], ["CSV", "\ufeffRun ID"]]) {
    const [download] = await Promise.all([
      page.waitForEvent("download"), page.getByRole("link", { name: `Download ${format}` }).click(),
    ]);
    const target = info.outputPath(download.suggestedFilename());
    await download.saveAs(target);
    expect(download.suggestedFilename()).toMatch(/^limitdesk-2026-12-04-/);
    expect((await readFile(target)).subarray(0, 200).toString("utf8")).toContain(signature);
  }
});

test("preserves a run after a malformed upload and recovers from a failed fetch", async ({ page }) => {
  await page.goto("/");
  const before = await (await page.request.get("/api/runs")).json();
  await page.getByRole("button", { name: "New run" }).click();
  await page.getByLabel("Prior date").fill("2026-12-03");
  await page.getByLabel("As-of date").fill("2026-12-04");
  const malformed = await Promise.all(files.map(async slot => ({
    name: slot + ".csv",
    mimeType: "text/csv",
    buffer: slot === "current_risk" ? Buffer.from("wrong,header\n") : await readFile(resolve(fixtures, slot + ".csv")),
  })));
  await page.getByLabel("CSV files").setInputFiles(malformed);
  await page.getByRole("button", { name: "Reconcile inputs" }).click();
  await expect(page.getByRole("dialog").getByRole("alert")).toContainText("current_risk.csv has the wrong version 1 headers");
  await page.getByRole("button", { name: "Cancel" }).click();
  expect(await (await page.request.get("/api/runs")).json()).toEqual(before);

  await page.route("**/api/session", route => route.fulfill({ status: 503, json: { detail: "Temporary test outage." } }), { times: 1 });
  await page.reload();
  await expect(page.getByRole("main").getByRole("alert")).toContainText("Temporary test outage.");
  await page.getByRole("button", { name: "Retry" }).click();
  await expect(page.getByRole("button", { name: "New run" })).toBeVisible();
  await expect(page.getByRole("main").getByRole("alert")).toHaveCount(0);
});

test("seeded mobile walkthrough is read-only and keeps evidence below the ledger", async ({ page }, info) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("http://127.0.0.1:8766/");
  await expect(page.getByText("Read-only demo", { exact: true })).toBeVisible();
  await page.keyboard.press("Tab");
  await expect(page.getByRole("link", { name: "Skip to main content" })).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.locator("#main-content")).toBeFocused();
  await page.getByRole("link", { name: /Facility D/ }).click();
  await expect(page.getByRole("complementary", { name: "Facility D" })).toBeVisible();
  const ledger = await page.getByRole("region", { name: "Reconciliation ledger" }).boundingBox();
  const evidence = await page.getByRole("complementary", { name: "Facility D" }).boundingBox();
  expect(evidence!.y).toBeGreaterThan(ledger!.y + ledger!.height);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  expect((await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa"]).analyze()).violations).toEqual([]);
  await page.screenshot({ path: info.outputPath("mobile-evidence.png"), fullPage: true });
  await page.getByRole("button", { name: "Open navigation" }).click();
  await page.getByRole("link", { name: "Overview", exact: true }).click();
  await page.getByRole("link", { name: "Open corrected run" }).click();
  await expect(page.getByRole("heading", { name: "Exposure exceeds the effective policy limit" })).toBeVisible();
  await expect(page.getByRole("button", { name: "New run" })).toHaveCount(0);
});
