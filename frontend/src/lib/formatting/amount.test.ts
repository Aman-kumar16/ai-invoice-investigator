import { expect, it } from "vitest";
import { amount } from "./amount";
// Decimal strings retain sub-cent precision and missing values stay distinct from zero.
it("formats invoice values", () => {
  expect(amount("1.2345", "EUR")).toBe("€1.2345");
  expect(amount("0.00", "EUR")).toBe("€0.00");
  expect(amount(null, "EUR")).toBe("—");
});
