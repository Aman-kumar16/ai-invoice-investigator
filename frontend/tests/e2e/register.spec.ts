import { expect, test } from "@playwright/test";
import { pendingReview } from "../fixtures/review";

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
    review: pendingReview,
    matching: {
      status: "hold",
      investigation_mode: "gemini",
      po_number: "PO-001",
      receipt_ids: ["GR-001"],
      issues: [
        {
          kind: "price_mismatch",
          line_number: "1",
          message: "Unit prices differ",
          expected: "100.00",
          actual: "120.00",
          net_delta: "20.00",
        },
      ],
    },
  };
  let submitted = false;
  let requests = 0;
  let polls = 0;
  const pending = { status: "processing", result: null, error: null };
  const completed = {
    status: "completed",
    error: null,
    result: {
      cause: "Changed unit price",
      uncertain: false,
      gaps: [],
      recommendation: "Ask procurement to review the order",
      citations: [
        {
          id: "EMAIL-A",
          title: "Purchase terms",
          text: "Confirmed by procurement.",
        },
      ],
    },
  };
  await page.route("**/api/v1/invoices/1/investigate", (route) => {
    expect(route.request().method()).toBe("POST");
    requests++;
    return route.fulfill({
      status: 202,
      json: { ...invoice, investigation: { ...pending, status: "queued" } },
    });
  });
  await page.route("**/api/v1/invoices", (route) => {
    if (route.request().method() === "POST") {
      submitted = true;
      expect(route.request().headers()["content-type"]).toContain(
        "multipart/form-data",
      );
      return route.fulfill({
        status: 202,
        json: { ...invoice, status: "queued", data: null, matching: null },
      });
    }
    const investigation = requests
      ? ++polls === 1
        ? pending
        : completed
      : null;
    return route.fulfill({
      json: submitted ? [{ ...invoice, investigation }] : [],
    });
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
  await expect(dialog.getByText("On hold", { exact: true })).toBeVisible();
  await expect(dialog.getByText("GR-001")).toBeVisible();
  await expect(dialog.getByText(/100\.00/)).toBeVisible();
  await expect(dialog.getByText(/^.20\.00$/)).toBeVisible();
  // The invoice stays held while the separate investigation finishes.
  expect(requests).toBe(0);
  await dialog.getByRole("button", { name: "Investigate" }).click();
  await expect(dialog.getByText("Reviewing evidence...")).toBeVisible();
  await expect(dialog.getByText("Changed unit price")).toBeVisible();
  await dialog.getByText("EMAIL-A").click();
  await expect(dialog.getByText("Confirmed by procurement.")).toBeVisible();
  await expect(dialog.getByText("On hold", { exact: true })).toBeVisible();
  expect(requests).toBe(1);
  expect(await dialog.evaluate((el) => el.scrollWidth <= el.clientWidth)).toBe(
    true,
  );
  await page.keyboard.press("Escape");
  await page.getByRole("button", { name: /INV-101.*On hold/ }).click();
  await expect(dialog.getByText("€120.00").first()).toBeVisible();
  await expect(page.locator("body")).toHaveJSProperty("scrollWidth", 375);
});
