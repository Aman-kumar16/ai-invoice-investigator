export function amount(
  value: string | null | undefined,
  currency?: string | null,
) {
  if (!value) return "—";
  if (!Number.isFinite(Number(value))) return value;
  return new Intl.NumberFormat("en-GB", {
    ...(currency && /^[A-Z]{3}$/.test(currency)
      ? { style: "currency", currency }
      : {}),
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(value as Intl.StringNumericLiteral);
}

export function unitLabel(code: string | null | undefined) {
  return code === "C62" ? "pcs" : (code ?? "—");
}

const quantityFormat = new Intl.NumberFormat("en-GB", {
  maximumFractionDigits: 8,
});

export function quantity(value: string | null | undefined) {
  return value == null
    ? "—"
    : quantityFormat.format(value as Intl.StringNumericLiteral);
}
