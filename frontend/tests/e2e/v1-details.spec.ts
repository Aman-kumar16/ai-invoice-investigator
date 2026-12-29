import { expect, test } from "@playwright/test";
import type { components } from "../../src/lib/api/v1.generated";

type Detail = components["schemas"]["InvoiceDetail"];

const now = "2026-12-10T12:00:00Z";
const detail: Detail = {
  id: "invoice-105",
  invoice_number: "DT-2026-105",
  supplier_name: "Demo Technik GmbH",
  gross_amount: "20230",
  currency: "EUR",
  validation_status: "exception",
  approval_status: "pending",
  created_at: now,
  processing_status: "completed",
  po_number: "PO-004",
  purchase_order_id: "po-004",
  supplier_id: "SUP-001",
  supplier_vat_id: "DE000000001",
  invoice_date: "2026-12-10",
  due_date: null,
  net_amount: "17000",
  tax_amount: "3230",
  file_name: "DT-2026-105.pdf",
  additional_charges: [],
  lines: [],
  validation_results: [
    {
      check: "unit_price",
      status: "failed",
      message: "Compared the agreed unit price.",
      expected: "800.00",
      actual: "850.00",
    },
    {
      check: "currency_match",
      status: "passed",
      message: "Compared the currency.",
      expected: "EUR",
      actual: "EUR",
    },
    {
      check: "invoice_tax",
      status: "skipped",
      message: "Invoice-level charge tax treatment is unspecified.",
    },
  ],
  job: {
    job_type: "invoice_processing",
    status: "completed",
    attempts: 1,
    available_at: now,
    error: null,
  },
  investigation: null,
  audit_events: [
    { id: 1, event_type: "submitted", details: {}, created_at: now },
  ],
  review: {
    can_investigate: true,
    approval_reason_required: true,
    approval_block_reason:
      "Complete the investigation before approving this exception.",
  },
};

// Coverage for the filter defaults, scroll controls, and recorded decision reasons.
test("keeps completeness in all checks and expands long review content", async ({
  page,
}) => {
  const invoice = structuredClone(detail);
  invoice.validation_results = [
    { check: "currency", status: "passed", message: "Currency is required." },
    ...Array.from({ length: 6 }, () => ({
      check: "currency_match",
      status: "passed",
      message: "Currencies match.",
      expected: "EUR",
      actual: "EUR",
    })),
    { check: "purchase_order_line", status: "skipped", message: "Skipped." },
  ];
  invoice.validation_status = "matched";
  invoice.approval_status = "approved";
  invoice.audit_events = Array.from({ length: 6 }, (_, id) => ({
    id,
    event_type: id === 5 ? "decision_approved" : "submitted",
    created_at: now,
    details:
      id === 5
        ? { reason: "Approved after review. ".repeat(20) + "End of reason." }
        : {},
  }));
  await page.route("**/api/v1/invoices/*", (route) =>
    route.fulfill({ json: invoice }),
  );
  await page.goto("/#/invoices/invoice-105");
  const validation = page.getByRole("region", {
    name: "Validation",
    exact: true,
  });
  const review = page.getByRole("region", { name: "Human Review" });
  await expect(validation.getByRole("combobox")).toHaveValue("key");
  await expect(validation.getByText("Invoice currency present")).toHaveCount(0);
  await expect(
    validation.getByRole("button", { name: "Expand checks" }),
  ).toBeVisible();
  await validation.getByRole("button", { name: "Expand checks" }).click();
  await expect(
    validation.getByRole("button", { name: "Collapse checks" }),
  ).toHaveAttribute("aria-expanded", "true");
  await validation.getByRole("combobox").selectOption("all");
  await expect(
    validation.getByRole("row", {
      name: /Invoice currency present.*Present.*EUR/,
    }),
  ).toBeVisible();
  await validation.getByRole("combobox").selectOption("skipped");
  await expect(
    validation.getByRole("row", {
      name: /No verified purchase order.*N\/A.*—.*Skipped/,
    }),
  ).toBeVisible();
  await expect(
    review.getByText("End of reason.", { exact: false }),
  ).toHaveCount(0);
  await review.getByRole("button", { name: "Show full reason" }).click();
  await expect(
    review.getByText("End of reason.", { exact: false }),
  ).toBeVisible();
  await expect(
    review.getByRole("button", { name: "Approve invoice" }),
  ).toHaveCount(0);
  const audit = page.getByRole("region", { name: "Audit history" });
  await audit.getByRole("button", { name: "Expand history" }).click();
  await expect(
    audit.getByRole("button", { name: "Collapse history" }),
  ).toHaveAttribute("aria-expanded", "true");
});

// Inspect evidence, record a justified decision, and verify persisted final review.
test("requires investigation, lets the reviewer inspect an excerpt, and records the reason", async ({
  page,
}) => {
  const invoice = structuredClone(detail);
  const base = "/api/v1/invoices/invoice-105";
  await page.route("**/api/v1/**", async (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path === base) return route.fulfill({ json: invoice });
    if (path === `${base}/investigate`) {
      invoice.investigation = {
        id: "investigation-1",
        status: "completed",
        resolved_at: null,
        resolution_notes: null,
        evidence: [
          {
            ref: "email:MSG-403",
            excerpt: "I approve EUR 850 per unit for quotation Q-784.",
          },
        ],
        findings: [
          {
            discrepancy_id: 1,
            check: "unit_price",
            explanation: "The quotation increased the price.",
            evidence_refs: ["email:MSG-403"],
            limitations: ["The purchase order still lists the original price."],
            contradictions: ["The purchase order and quotation disagree."],
            unresolved_questions: ["Has procurement confirmed the change?"],
          },
        ],
        recommendations: [
          {
            discrepancy_id: 1,
            action: "Review the quotation.",
            reasoning: "It documents the revised terms.",
          },
        ],
      };
      invoice.review = {
        can_investigate: false,
        approval_reason_required: true,
        approval_block_reason: null,
      };
      return route.fulfill({ status: 202, json: { invoice_id: invoice.id } });
    }
    if (path === `${base}/decision`) {
      expect(route.request().postDataJSON()).toEqual({
        action: "approve",
        reason: "Verified quotation Q-784",
      });
      invoice.approval_status = "approved";
      invoice.review.approval_block_reason =
        "This invoice already has a final decision.";
      invoice.audit_events.push({
        id: 2,
        event_type: "decision_approved",
        details: { reason: "Verified quotation Q-784" },
        created_at: now,
      });
      return route.fulfill({
        json: { invoice_id: invoice.id, approval_status: "approved" },
      });
    }
    return route.fulfill({ status: 404 });
  });
  await page.goto("/#/invoices/invoice-105");
  await expect(
    page.getByRole("row", { name: /Unit price.*800.*850.*Failed/ }),
  ).toBeVisible();
  await page.getByLabel("Check status").selectOption("skipped");
  await expect(
    page.getByText("Invoice-level charge tax treatment is unspecified."),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Approve invoice" }),
  ).toBeDisabled();
  await page.getByRole("button", { name: "Investigate with AI" }).click();
  await expect(
    page.getByRole("heading", { name: "Sources", exact: true }),
  ).toBeVisible();
  await page.getByRole("button", { name: "email:MSG-403" }).click();
  const evidence = page.getByRole("dialog", { name: "Evidence excerpt" });
  await expect(
    evidence.getByText("I approve EUR 850 per unit for quotation Q-784."),
  ).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(evidence).toHaveCount(0);
  await expect(
    page.getByText("The purchase order and quotation disagree."),
  ).toBeVisible();
  await page.getByRole("button", { name: "Approve invoice" }).click();
  const confirm = page.getByRole("dialog", { name: "Approve invoice" });
  await confirm.getByRole("button", { name: "Confirm approval" }).click();
  await expect(
    confirm.getByText("Enter a reason for this decision."),
  ).toBeVisible();
  await confirm.getByLabel("Justification").fill("Verified quotation Q-784");
  await confirm.getByRole("button", { name: "Confirm approval" }).click();
  await expect(page.getByText("Final decision recorded")).toBeVisible();
  await expect(
    page
      .getByRole("region", { name: "Audit history" })
      .getByText("Verified quotation Q-784"),
  ).toBeVisible();
  await page.reload();
  await expect(page.getByText("Final decision recorded")).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Reject invoice" }),
  ).toHaveCount(0);
});

// A failed investigation retries the existing job and preserves validation.
test("retries a failed investigation in its original stage", async ({
  page,
}) => {
  const invoice = structuredClone(detail);
  invoice.job = {
    job_type: "investigation",
    status: "failed",
    attempts: 4,
    available_at: now,
    error: "Investigation service unavailable.",
  };
  invoice.review.can_investigate = false;
  invoice.investigation = {
    id: "int-1",
    status: "failed",
    findings: [],
    evidence: [],
    recommendations: [],
    resolved_at: null,
    resolution_notes: null,
  };
  await page.route("**/api/v1/invoices/invoice-105**", async (route) => {
    if (route.request().url().endsWith("/retry")) {
      invoice.job!.status = "queued";
      invoice.investigation!.status = "pending";
      return route.fulfill({ status: 202, json: { invoice_id: invoice.id } });
    }
    return route.fulfill({ json: invoice });
  });
  await page.goto("/#/invoices/invoice-105");
  await expect(page.getByRole("alert")).toContainText(
    "Investigation service unavailable.",
  );
  await page.getByRole("button", { name: "Retry investigation" }).click();
  await expect(page.getByText("Investigation queued…")).toBeVisible();
  await expect(
    page.getByRole("row", { name: /Unit price.*Failed/ }),
  ).toBeVisible();
});

// A read failure can recover, and an intake retry reuses the invoice record.
test("recovers from a detail error and retries failed invoice processing", async ({
  page,
}) => {
  const invoice = structuredClone(detail);
  invoice.invoice_number = null;
  invoice.validation_results = null;
  invoice.validation_status = "failed";
  invoice.job = {
    job_type: "invoice_processing",
    status: "failed",
    attempts: 4,
    available_at: now,
    error: "Extraction failed.",
  };
  invoice.review.can_investigate = false;
  let firstRead = true;
  await page.route("**/api/v1/invoices/invoice-105**", async (route) => {
    if (route.request().url().endsWith("/retry")) {
      expect(route.request().method()).toBe("POST");
      invoice.job!.status = "queued";
      invoice.validation_status = "pending";
      return route.fulfill({ status: 202, json: { invoice_id: invoice.id } });
    }
    if (firstRead) {
      firstRead = false;
      return route.fulfill({
        status: 503,
        json: { detail: "Invoice service unavailable." },
      });
    }
    return route.fulfill({ json: invoice });
  });
  await page.goto("/#/invoices/invoice-105");
  await expect(page.getByRole("alert")).toContainText(
    "Invoice service unavailable.",
  );
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(page.getByRole("alert")).toContainText("Extraction failed.");
  await page.getByRole("button", { name: "Retry invoice processing" }).click();
  await expect(page.getByRole("status")).toContainText(
    "Invoice processing queued…",
  );
  await expect(page).toHaveURL(/#\/invoices\/invoice-105$/);
});
