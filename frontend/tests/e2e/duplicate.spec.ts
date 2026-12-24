import { expect, test } from "@playwright/test";
import { pendingReview } from "../fixtures/review";

// A repeated invoice number needs a direct link to the other record in this session.
test("inspect a possible duplicate without a model call", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 });
  const first = {
    id: "1",
    filename: "original.xml",
    created_at: "2026-12-24T11:00:00Z",
    status: "completed",
    review: pendingReview,
    warnings: [],
    data: {
      invoice_number: "INV-101",
      currency: "EUR",
      lines: [],
      charges: [],
    },
    matching: {
      status: "matched",
      po_number: "PO-001",
      receipt_ids: [],
      issues: [],
    },
  };
  const duplicate = {
    ...first,
    id: "2",
    filename: "repeated.xml",
    data: {
      ...first.data,
      charges: [{ line_number: "1", amount: "8", reason: "Freight" }],
    },
    matching: {
      ...first.matching,
      status: "hold",
      investigation_mode: "local",
      issues: [
        {
          kind: "duplicate_invoice",
          related_invoice_id: first.id,
          message: "Same supplier and invoice number.",
        },
        {
          kind: "unexpected_charge",
          line_number: "1",
          message: "Check the fee.",
          expected: "0",
          actual: "8",
        },
      ],
    },
  };
  await page.route("**/api/v1/invoices", (route) =>
    route.fulfill({ json: [duplicate, first] }),
  );
  await page.goto("/");
  await page.getByRole("button", { name: /INV-101.*On hold/ }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByText("Possible duplicate invoice")).toBeVisible();
  await expect(
    dialog.getByRole("button", { name: "Investigate" }),
  ).toHaveAccessibleDescription(/local records only/);
  await expect(dialog.getByText("Freight")).toBeVisible();
  await expect(dialog.getByText("PO line 1")).toBeVisible();
  await dialog.getByRole("button", { name: "View related invoice" }).click();
  await expect(dialog.getByText("original.xml")).toBeVisible();
  await expect(dialog.getByText("Matched", { exact: true })).toBeVisible();
  await expect(
    dialog.getByRole("button", { name: "View related invoice" }),
  ).toHaveCount(0);
});
