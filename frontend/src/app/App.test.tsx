import { afterEach, expect, it, vi } from "vitest";
import "@testing-library/jest-dom/vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import App from "./App";
import { pendingReview } from "../../tests/fixtures/review";
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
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
          review: pendingReview,
          warnings: [],
          matching: status ? { status } : null,
        },
      ]),
    ),
  );
  render(<App />);
  expect(await screen.findByText(label!)).toBeVisible();
});
