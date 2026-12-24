import { expect, test } from "@playwright/test";
import { pendingReview } from "../fixtures/review";

// Verify that an escalation needs a reason and a resolved hold still needs approval.
test("review a missing receipt through final approval", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 });
  const review = { ...pendingReview };
  review.resolution = "open";
  review.available_update = "receiving";
  const invoice = {
    id: "1",
    filename: "waiting.xml",
    created_at: "2026-12-24T11:00:00Z",
    status: "completed",
    warnings: [],
    data: { lines: [], invoice_number: "INV-1" },
    matching: {
      status: "hold",
      investigation_mode: "gemini",
      po_number: "PO-002",
      issues: [],
      receipt_ids: [],
    },
    review,
  };
  await page.route("**/api/v1/invoices", (route) =>
    route.fulfill({ json: [invoice] }),
  );
  await page.route("**/api/v1/invoices/1/review", (route) => {
    const body = route.request().postDataJSON();
    expect(route.request().method()).toBe("POST");
    if (body.action === "escalate") {
      expect(body).toEqual({
        action: "escalate",
        recipient: "receiving",
        note: "Check delivery",
      });
      review.resolution = "awaiting_action";
      review.recipient = "receiving";
    } else if (body.action === "apply_update") {
      review.resolution = "resolved";
      review.available_update = null;
      review.recipient = null;
      invoice.matching.status = "matched";
    } else {
      expect(body).toEqual({ action: "approve" });
      review.decision = "approved";
    }
    review.history.push({
      action: body.action,
      note: body.note ?? null,
      actor: "reviewer",
      at: "2026-12-24T11:01:00Z",
      details: {},
    });
    return route.fulfill({ json: invoice });
  });
  await page.goto("/");
  await page.getByRole("button", { name: /INV-1/ }).click();
  const dialog = page.getByRole("dialog");
  const action = dialog.getByLabel("Review action");
  await expect(action.locator("option[value=approve]")).toHaveCount(0);
  await action.selectOption("escalate");
  await dialog.getByLabel("Responsible party").selectOption("receiving");
  const escalate = dialog.getByRole("button", { name: "Escalate" });
  await expect(escalate).toBeDisabled();
  await dialog.getByLabel("Reason").fill("Check delivery");
  await escalate.click();
  await expect(
    dialog.getByText(/Awaiting action from receiving/),
  ).toBeVisible();
  await action.selectOption("apply_update");
  expect(await dialog.evaluate((el) => el.scrollWidth <= el.clientWidth)).toBe(
    true,
  );
  await dialog.getByRole("button", { name: /Apply demo update/ }).click();
  await expect(
    dialog.getByText(/Exception resolved. Approval pending/),
  ).toBeVisible();
  await action.selectOption("approve");
  await dialog.getByRole("button", { name: "Approve invoice" }).click();
  await expect(dialog.getByText(/Decision recorded as approved/)).toBeVisible();
  await expect(action.locator("option")).toHaveCount(1);
  await dialog.getByText("Audit history (3)").click();
  await expect(dialog.getByText("Check delivery")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(
    page.getByRole("button", { name: /INV-1.*approved/i }),
  ).toBeVisible();
});
