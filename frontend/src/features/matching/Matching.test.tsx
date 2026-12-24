import { afterEach, expect, it, vi } from "vitest";
import "@testing-library/jest-dom/vitest";
import { cleanup, render, screen } from "@testing-library/react";
import { Matching } from "./Matching";
afterEach(cleanup);
// A matched result does not authorize payment.
it("distinguishes matching from approval", () => {
  render(
    <Matching
      currency="EUR"
      onOpen={vi.fn()}
      result={{
        status: "matched",
        investigation_mode: "gemini",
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
      onOpen={vi.fn()}
      result={{
        status: "hold",
        investigation_mode: "gemini",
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

// Charges are money even when the expected fee is zero.
it("shows missing orders alongside extra charges in the invoice currency", () => {
  render(
    <Matching
      currency="EUR"
      onOpen={vi.fn()}
      result={{
        status: "hold",
        investigation_mode: "local",
        po_number: null,
        receipt_ids: [],
        issues: [
          {
            kind: "invalid_order",
            message: "Order is missing",
            line_number: null,
            actual: null,
            expected: null,
            net_delta: null,
          },
          {
            kind: "unexpected_charge",
            message: "Delivery fee",
            line_number: "2",
            actual: "5.1",
            expected: "0",
            net_delta: "5.10",
          },
        ],
      }}
    />,
  );
  expect(screen.getByText("Missing or invalid purchase order")).toBeVisible();
  expect(screen.getByText("Unexpected charge / Line 2")).toBeVisible();
  expect(screen.getByText("\u20ac0.00")).toBeVisible();
  expect(screen.getAllByText("\u20ac5.10")).toHaveLength(2);
  expect(screen.queryByRole("button")).toBeNull();
});
