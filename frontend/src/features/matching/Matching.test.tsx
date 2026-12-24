import { afterEach, expect, it } from "vitest";
import "@testing-library/jest-dom/vitest";
import { cleanup, render, screen } from "@testing-library/react";
import { Matching } from "./Matching";
afterEach(cleanup);
// A matched result does not authorize payment.
it("distinguishes matching from approval", () => {
  render(
    <Matching
      currency="EUR"
      result={{
        status: "matched",
        po_number: "PO-001",
        receipt_ids: ["GR-1", "GR-2"],
        issues: [],
      }}
    />,
  );
  expect(screen.getByText("GR-1, GR-2")).toBeVisible();
  expect(screen.getByText(/Approval is a separate step/)).toBeVisible();
});

// Preserve a zero billable quantity and avoid treating missing receipts as a price.
it("displays receipt and quantity issues without currency formatting", () => {
  render(
    <Matching
      currency="EUR"
      result={{
        status: "hold",
        po_number: "PO-001",
        receipt_ids: [],
        issues: [
          {
            kind: "quantity_mismatch",
            line_number: "1",
            message: "Too many units",
            expected: "0",
            actual: "5",
            net_delta: null,
          },
          {
            kind: "missing_receipt",
            line_number: "2",
            message: "No receipt found",
            expected: null,
            actual: null,
            net_delta: null,
          },
        ],
      }}
    />,
  );
  expect(screen.getByText("None linked")).toBeVisible();
  expect(screen.getByText("0")).toBeVisible();
  expect(screen.getByText("5")).toBeVisible();
  expect(screen.getByText("No receipt found")).toBeVisible();
  expect(screen.queryByText("Net difference")).toBeNull();
});
