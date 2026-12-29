export function amount(
  value: string | null | undefined,
  currency?: string | null,
) {
  if (!value) return "—";
  if (
    !currency ||
    !/^[A-Z]{3}$/.test(currency) ||
    !Number.isFinite(Number(value))
  )
    return value;
  return new Intl.NumberFormat("en-GB", {
    style: "currency",
    currency,
    maximumFractionDigits: 8,
  }).format(value as Intl.StringNumericLiteral);
}

const quantityFormat = new Intl.NumberFormat("en-GB", {
  maximumFractionDigits: 8,
});

export function quantity(value: string | null | undefined) {
  return value == null
    ? "—"
    : quantityFormat.format(value as Intl.StringNumericLiteral);
}
