import { expect, test } from "@playwright/test";

// Goods receipts can be traced through the exact order line and supplier IDs.
test("follows a receipt to the purchase order and filters orders by supplier", async ({
  page,
}) => {
  const supplier = {
    id: "sup-1",
    name: "Bearing Supply",
    vat_id: "DE123",
    address: null,
  };
  const order = {
    id: "order-1",
    po_number: "PO-194",
    supplier_id: supplier.id,
    currency: "EUR",
    issued_date: "2026-12-01",
    status: "approved",
  };
  const line = {
    id: "line-20",
    purchase_order_id: order.id,
    line_reference: "20",
    item_name: "Sealed bearing",
    quantity: "60",
    unit_price: "10.75",
    unit_of_measure: "C62",
  };
  const receipt = {
    id: "receipt-1",
    purchase_order_line_id: line.id,
    received_quantity: "37.125",
    received_date: "2026-12-10",
  };
  await page.route("**/api/v1/**", (route) => {
    const url = new URL(route.request().url());
    const fixtures: Record<string, unknown> = {
      "/invoices": [],
      "/suppliers": [supplier],
      "/suppliers/sup-1": supplier,
      "/purchase-orders": [order],
      "/purchase-orders/order-1": order,
      "/purchase-orders/order-1/lines": [line],
      "/goods-receipts": [receipt],
    };
    const json = fixtures[url.pathname.replace("/api/v1", "")];
    return json ? route.fulfill({ json }) : route.fulfill({ status: 404 });
  });
  await page.goto("/#/goods-receipts");
  await expect(
    page.getByRole("columnheader", { name: "Receipt ID" }),
  ).toBeVisible();
  await expect(
    page.getByRole("cell", { name: "pcs", exact: true }),
  ).toBeVisible();
  await expect(
    page.getByRole("row", {
      name: /receipt-1.*PO-194.*20.*Sealed bearing.*37.125/,
    }),
  ).toBeVisible();
  await page.getByRole("link", { name: "PO-194" }).click();
  await expect(page.getByRole("heading", { name: "PO-194" })).toBeVisible();
  await expect(
    page.getByRole("columnheader", { name: "Line reference", exact: true }),
  ).toBeVisible();
  await expect(
    page
      .getByRole("region", { name: "Purchase order lines" })
      .getByText("Sealed bearing"),
  ).toBeVisible();
  await page.getByRole("link", { name: "Suppliers", exact: true }).click();
  await expect(page.getByText("DE123")).toBeVisible();
  await expect(
    page.getByRole("columnheader", { name: "Supplier ID" }),
  ).toBeVisible();
  await page.getByRole("link", { name: /Orders for Bearing Supply/ }).click();
  await expect(
    page.getByRole("combobox", { name: "Supplier", exact: true }),
  ).toHaveValue("sup-1");
  await expect(page.getByRole("link", { name: "PO-194" })).toBeVisible();
});
