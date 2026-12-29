import { expect, test } from "@playwright/test";

// Preview is read-only. Submission opens the backend-assigned invoice.
test("opens a sample preview before submitting it", async ({ page }) => {
  let submissions = 0;
  await page.route("**/api/v1/**", async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    if (path === "/api/v1/invoice-samples")
      return route.fulfill({
        json: [
          {
            id: "s01",
            name: "Three-way match",
            description: "Compare a fully received order.",
            file_name: "match.pdf",
          },
        ],
      });
    if (path === "/api/v1/invoice-samples/s01")
      return route.fulfill({
        status: 503,
        json: { detail: "Invoice PDF unavailable." },
      });
    if (path === "/api/v1/invoices" && request.method() === "POST") {
      submissions++;
      expect(request.postDataJSON()).toEqual({ sample_id: "s01" });
      return route.fulfill({ status: 202, json: { invoice_id: "inv-1" } });
    }
    if (path === "/api/v1/invoices") return route.fulfill({ json: [] });
    return route.fulfill({
      status: 404,
      json: { detail: "Invoice not found." },
    });
  });
  await page.goto("/");
  await expect(page.getByText("No invoices in this session")).toBeVisible();
  await page
    .getByRole("link", { name: "Select sample invoice" })
    .first()
    .click();
  await page.getByRole("link", { name: /Three-way match/ }).click();
  await expect(page.getByText("Compare a fully received order.")).toBeVisible();
  await expect(page.getByRole("alert")).toContainText(
    "Invoice PDF unavailable.",
  );
  expect(submissions).toBe(0);
  await page.getByRole("button", { name: "Submit sample invoice" }).click();
  await expect(page).toHaveURL(/#\/invoices\/inv-1$/);
  expect(submissions).toBe(1);
});
