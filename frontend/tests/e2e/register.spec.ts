import { expect, test } from "@playwright/test";

// Exercise a queued upload through its completed details on a narrow screen.
test("upload and revisit the extracted invoice", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 });
  const invoice = {
    id: "1",
    filename: "invoice.xml",
    created_at: "2026-12-23T12:00:00Z",
    error: null,
    warnings: [],
    supplier_id: "SUP-001",
    data: {
      invoice_number: "INV-101",
      supplier_name: "Demo Technik GmbH",
      lines: [],
      gross_total: "120.00",
      currency: "EUR",
    },
    status: "completed",
  };
  let submitted = false;
  await page.route("**/api/v1/invoices", (route) => {
    if (route.request().method() === "POST") {
      submitted = true;
      expect(route.request().headers()["content-type"]).toContain(
        "multipart/form-data",
      );
      return route.fulfill({
        status: 202,
        json: { ...invoice, status: "queued", data: null },
      });
    }
    return route.fulfill({ json: submitted ? [invoice] : [] });
  });
  await page.goto("/");
  await expect(page.getByText(/will appear/)).toBeVisible();
  await page.getByLabel("Upload an invoice").setInputFiles({
    name: "invoice.xml",
    mimeType: "application/xml",
    buffer: Buffer.from("<Invoice/>"),
  });
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByText("SUP-001")).toBeVisible();
  await page.keyboard.press("Escape");
  await page.getByRole("button", { name: /INV-101/ }).click();
  await expect(dialog.getByText("€120.00")).toBeVisible();
  await expect(page.locator("body")).toHaveJSProperty("scrollWidth", 375);
});
