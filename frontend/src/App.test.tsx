import { afterEach, expect, it, vi } from "vitest";
import "@testing-library/jest-dom/vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import App from "./App";
import { upload, listInvoices } from "./api";
import { amount } from "./Details";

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
