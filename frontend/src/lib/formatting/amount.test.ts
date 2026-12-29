import { expect, it } from "vitest";
import { amount, quantity, unitLabel } from "./amount";
// Decimal strings retain sub-cent precision and missing values stay distinct from zero.
it("formats invoice values", () => {
  expect(amount("1.2345", "EUR")).toBe("€1.23");
  expect(amount("1.2", null)).toBe("1.20");
  expect(amount("0.00", "EUR")).toBe("€0.00");
  expect(amount(null, "EUR")).toBe("—");
});

// Known units get a label and other source codes remain readable.
it("formats standardized unit labels", () => {
  expect(unitLabel("C62")).toBe("pcs");
  expect(unitLabel("KGM")).toBe("KGM");
  expect(unitLabel(null)).toBe("—");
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
