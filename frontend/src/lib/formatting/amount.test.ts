import { expect, it } from "vitest";
import { amount, quantity } from "./amount";
// Decimal strings retain sub-cent precision and missing values stay distinct from zero.
it("formats invoice values", () => {
  expect(amount("1.2345", "EUR")).toBe("€1.2345");
  expect(amount("0.00", "EUR")).toBe("€0.00");
  expect(amount(null, "EUR")).toBe("—");
});

// Show significant decimal digits without padding every quantity to the database scale.
it("formats quantities without losing precision", () => {
  expect(quantity("20.00000000")).toBe("20");
  expect(quantity("100000000000001.12345678")).toBe(
    "100,000,000,000,001.12345678",
  );
  expect(quantity("0.00000000")).toBe("0");
  expect(quantity(null)).toBe("—");
});
