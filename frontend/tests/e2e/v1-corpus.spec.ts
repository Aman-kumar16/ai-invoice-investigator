import { expect, test, type Page } from "@playwright/test";
import { resolve } from "node:path";
import { readFile } from "node:fs/promises";

test.skip(
  !process.env.V1_BROWSER_CHECK,
  "Requires the seeded V1 browser fixture",
);

async function screenshot(page: Page, name: string) {
  const folder = process.env.V1_SCREENSHOT_DIR;
  if (folder) await page.screenshot({ path: resolve(folder, name + ".png") });
}

async function submit(page: Page, filename: string, preview = false) {
  await page.goto("/#/samples");
  await page
    .getByRole("link", { name: new RegExp(filename + "\\.pdf") })
    .click();
  if (preview) {
    await expect(
      page.getByTitle(`PDF preview of ${filename}.pdf`),
    ).toBeVisible();
    const downloadLink = page.getByRole("link", { name: "Download PDF" });
    const expectedFilename = filename + ".pdf";
    await expect(downloadLink).toHaveAttribute("download", expectedFilename);
    // The native PDF preview can also emit a download with the blob's generated name.
    const [download] = await Promise.all([
      page.waitForEvent(
        "download",
        (event) => event.suggestedFilename() === expectedFilename,
      ),
      downloadLink.click(),
    ]);
    expect(
      (await readFile(await download.path())).subarray(0, 5).toString(),
    ).toBe("%PDF-");
    // The browser's native viewer renders after the iframe element is attached.
    if (process.env.V1_SCREENSHOT_DIR) await page.waitForTimeout(800);
    await screenshot(page, "02-sample-preview");
  }
  await page.getByRole("button", { name: "Submit sample invoice" }).click();
  await expect(
    page.getByRole("heading", { name: filename, exact: true }),
  ).toBeVisible({ timeout: 15_000 });
}

async function decide(
  page: Page,
  action: string,
  confirmation: string,
  reason?: string,
) {
  await page.getByRole("button", { name: action, exact: true }).click();
  const dialog = page.getByRole("dialog", { name: action });
  if (reason)
    await dialog.getByRole("textbox", { name: /Justification/ }).fill(reason);
  await dialog.getByRole("button", { name: confirmation }).click();
  await expect(dialog).toHaveCount(0);
}

// Drive all eleven PDFs through the real HTTP API, queue, database and review policy.
test("reviews the nine V1 scenarios with a private register and persisted decisions", async ({
  page,
  browser,
}) => {
  test.setTimeout(120_000);
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/");
  await expect(page.getByText("No invoices in this session")).toBeVisible();
  await submit(page, "DT-2026-101", true);
  await expect(
    page
      .getByRole("region", { name: "Validation", exact: true })
      .getByText("Matched", { exact: true }),
  ).toBeVisible();
  await page.getByRole("button", { name: "View original PDF" }).click();
  await expect(page.getByTitle("PDF preview of DT-2026-101.pdf")).toBeVisible();
  await page.keyboard.press("Escape");
  await decide(page, "Approve invoice", "Confirm approval");
  await expect(page.getByText("Final decision recorded")).toBeVisible();

  await submit(page, "DI-2026-102");
  await expect(
    page.getByRole("row", {
      name: /Cumulative quantity vs received.*60.*60.*Passed/,
    }),
  ).toBeVisible();
  await submit(page, "DI-2026-103");
  await decide(page, "Approve invoice", "Confirm approval");
  await expect(page.getByText("Final decision recorded")).toBeVisible();
  await submit(page, "DI-2026-104");
  const previous = page.getByRole("row", {
    name: /Cumulative quantity vs received/,
  });
  await previous.getByText("Prior billing (1)").click();
  await expect(
    previous.getByRole("link", { name: "DI-2026-103" }),
  ).toBeVisible();

  await submit(page, "DT-2026-105");
  await expect(
    page.getByRole("button", { name: "Approve invoice" }),
  ).toBeDisabled();
  await page.getByRole("button", { name: "Investigate with AI" }).click();
  await page.getByRole("button", { name: "email:MSG-403" }).click();
  await expect(
    page.getByRole("dialog").getByText(/I approve EUR 850 per unit/),
  ).toBeVisible();
  await screenshot(page, "04-evidence");
  await page.keyboard.press("Escape");
  await expect(
    page.getByRole("button", { name: "Approve invoice" }),
  ).toBeEnabled();
  await page.evaluate(() => window.scrollTo(0, 0));
  await screenshot(page, "03-invoice-details");
  await decide(
    page,
    "Escalate",
    "Record escalation",
    "Verify the quotation with procurement",
  );
  await expect(
    page.getByText("Escalation recorded. This invoice is still pending."),
  ).toBeVisible();
  await decide(
    page,
    "Approve invoice",
    "Confirm approval",
    "Confirmed quotation Q-784",
  );
  await expect(page.getByText("Final decision recorded")).toBeVisible();
  const privateUrl = page.url();

  for (const [filename, check] of [
    ["DI-2026-106", "Cumulative quantity vs ordered"],
    ["DI-2026-107", "Cumulative quantity vs received"],
    ["DB-2026-108", "Purchase order reference"],
    ["DB-2026-109", "Purchase order reference"],
  ]) {
    await submit(page, filename);
    await expect(
      page.getByRole("row", { name: new RegExp(`^${check}.*Failed`) }),
    ).toBeVisible();
    await page.getByRole("button", { name: "Investigate with AI" }).click();
    await expect(
      page
        .getByRole("region", { name: "AI Investigation" })
        .getByText("Completed", { exact: true }),
    ).toBeVisible();
    await expect(
      page.getByRole("button", { name: "Approve invoice" }),
    ).toBeDisabled();
  }

  await submit(page, "DB-2026-110");
  await expect(
    page.getByRole("button", { name: "Approve invoice" }),
  ).toBeEnabled();
  await submit(page, "DB-2026-110");
  await expect(
    page.getByRole("link", { name: "Original invoice" }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Investigate with AI" }),
  ).toHaveCount(0);
  await expect(
    page.getByRole("button", { name: "Approve invoice" }),
  ).toBeDisabled();
  await decide(
    page,
    "Reject invoice",
    "Confirm rejection",
    "Duplicate of the original invoice",
  );
  await expect(
    page
      .getByRole("region", { name: "Audit history" })
      .getByText("Duplicate of the original invoice"),
  ).toBeVisible();

  await submit(page, "DT-2026-111");
  await expect(
    page.getByRole("row", { name: /Unexpected charges.*75.*Failed/ }),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Additional charges" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Investigate with AI" }).click();
  await expect(
    page.getByRole("button", { name: "Approve invoice" }),
  ).toBeEnabled();
  await decide(
    page,
    "Approve invoice",
    "Confirm approval",
    "Freight independently confirmed",
  );
  await expect(page.getByText("Final decision recorded")).toBeVisible();

  await page.goto("/#/invoices");
  await expect(page.getByRole("row")).toHaveCount(13);
  await screenshot(page, "01-invoice-register");
  const other = await browser.newPage();
  try {
    await other.goto(privateUrl);
    await expect(other.getByRole("alert")).toHaveText(/Invoice not found/);
    const invoicePath = new URL(privateUrl).hash.slice(1);
    expect(
      (
        await other.request.get(
          new URL(`/api/v1${invoicePath}/document`, privateUrl).href,
        )
      ).status(),
    ).toBe(404);
    await other.goto(new URL("/#/invoices", privateUrl).href);
    await expect(other.getByText("No invoices in this session")).toBeVisible();
  } finally {
    await other.close();
  }
});

// Check the seeded reference screens, keyboard skip link and narrow viewport overflow.
test("browses procurement and keeps tables inside the mobile viewport", async ({
  page,
  browser,
}) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/#/purchase-orders");
  await expect(page.getByRole("link", { name: "PO-010" })).toBeVisible();
  await screenshot(page, "05-purchase-orders");
  await page.getByRole("link", { name: "PO-010" }).click();
  await expect(
    page.getByRole("region", { name: "Purchase order lines" }).getByRole("row"),
  ).toHaveCount(3);
  await screenshot(page, "06-purchase-order-details");
  await page.getByRole("link", { name: "Goods Receipts", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Order lines without receipts" }),
  ).toBeVisible();
  await screenshot(page, "07-goods-receipts");
  await page.getByRole("link", { name: "Suppliers", exact: true }).click();
  await expect(
    page.getByRole("region", { name: "Supplier directory" }).getByRole("row"),
  ).toHaveCount(4);
  await screenshot(page, "08-suppliers");
  const mobile = await browser.newPage({
    viewport: { width: 390, height: 844 },
    isMobile: true,
    hasTouch: true,
  });
  try {
    await mobile.goto(new URL("/#/goods-receipts", page.url()).href);
    await expect(
      mobile.getByRole("heading", { name: "Order lines without receipts" }),
    ).toBeVisible();
    await mobile.keyboard.press("Tab");
    await expect(
      mobile.getByRole("link", { name: "Skip to content" }),
    ).toBeFocused();
    await mobile.keyboard.press("Enter");
    await expect(mobile.getByRole("main")).toBeFocused();
    expect(
      await mobile.evaluate(() => document.documentElement.scrollWidth),
    ).toBe(390);
    const receipts = mobile.getByRole("region", {
      name: "Goods receipt register",
    });
    expect(
      await receipts.evaluate(
        (region) => region.scrollWidth > region.clientWidth,
      ),
    ).toBe(true);
    await receipts.focus();
    await mobile.keyboard.press("ArrowRight");
    await expect
      .poll(() => receipts.evaluate((region) => region.scrollLeft))
      .toBeGreaterThan(0);
    await receipts.evaluate((region) => {
      region.scrollLeft = 0;
    });
    await mobile.evaluate(() => window.scrollTo(0, 0));
    await screenshot(mobile, "09-mobile");
  } finally {
    await mobile.close();
  }
});
