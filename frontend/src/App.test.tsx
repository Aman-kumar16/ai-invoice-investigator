import { afterEach, expect, it, vi } from "vitest";
import "@testing-library/jest-dom/vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import App from "./App";
import { upload, listInvoices } from "./api";
import { amount, Matching } from "./Details";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

// Invalid uploads must be stopped before their contents leave the browser.
it.each([
  new File(["test"], "test.exe"),
  new File([], "empty.pdf"),
  new File([new Uint8Array(5242881)], "large.xml"),
])("rejects invalid files locally", async (file) => {
  const fetch = vi.fn();
  vi.stubGlobal("fetch", fetch);
  await expect(upload(file)).rejects.toThrow("Choose");
  expect(fetch).not.toHaveBeenCalled();
});

// Preserve the server's validation error without rendering HTML.
it("displays the API error, then lets the user retry", async () => {
  const fetch = vi
    .fn()
    .mockImplementation(() => Promise.resolve(Response.json([])))
    .mockResolvedValueOnce(Response.json([]))
    .mockResolvedValueOnce(
      Response.json({ detail: "Unsupported profile" }, { status: 422 }),
    );
  vi.stubGlobal("fetch", fetch);
  render(<App />);
  await screen.findByText(/will appear/);
  fireEvent.click(screen.getByText("Price change agreed"));
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Unsupported profile",
  );
  expect(fetch.mock.calls[1][0]).toBe("/api/v1/samples/DEV-PRICE-A");
  expect(screen.getByRole("button", { name: "Choose file" })).toBeEnabled();
});

// Avoid exposing proxy response bodies and internal stack traces.
it("handles an HTML gateway failure", async () => {
  vi.stubGlobal(
    "fetch",
    vi
      .fn()
      .mockResolvedValue(
        new Response("<html>proxy failure</html>", { status: 502 }),
      ),
  );
  await expect(listInvoices()).rejects.toThrow("unavailable");
});

// Decimal strings retain sub-cent precision and missing values stay distinct from zero.
it("formats invoice values", () => {
  expect(amount("1.2345", "EUR")).toBe("€1.2345");
  expect(amount("0.00", "EUR")).toBe("€0.00");
  expect(amount(null, "EUR")).toBe("—");
});

// Only confirmed matches should use the matched register badge.
it.each([
  ["hold", "On hold"],
  ["review", "Needs review"],
  ["matched", "Matched"],
  [null, "Extracted"],
])("renders register status for %s", async (status, label) => {
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue(
      Response.json([
        {
          id: "1",
          filename: "demo.xml",
          created_at: "2026-12-23T12:00:00Z",
          status: "completed",
          warnings: [],
          matching: status ? { status } : null,
        },
      ]),
    ),
  );
  render(<App />);
  expect(await screen.findByText(label!)).toBeVisible();
});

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
