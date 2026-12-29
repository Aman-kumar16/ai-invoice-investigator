import { useCallback } from "react";
import { orderPath, useLocation } from "../app/location";
import {
  orderDetails,
  orderRegister,
  receiptRegister,
} from "../features/workbench/procurement";
import {
  BackLink,
  DateValue,
  Empty,
  ErrorNotice,
  Loading,
  PageHeader,
  Status,
  Table,
} from "../features/workbench/ui";
import { useResource } from "../features/workbench/useResource";
import { api } from "../lib/api/v1";
import { amount, quantity, unitLabel } from "../lib/formatting/amount";

export function PurchaseOrders() {
  const { params } = useLocation();
  const supplierId = params.get("supplier") ?? "";
  const load = useCallback(
    (signal: AbortSignal) => orderRegister(signal, supplierId || undefined),
    [supplierId],
  );
  const { data, error, refresh } = useResource(load);
  return (
    <>
      <PageHeader
        title="Purchase Orders"
        description="Inspect the purchase orders used for invoice validation."
      />
      {error && <ErrorNotice message={error} retry={refresh} />}
      {!data && !error && <Loading>Loading purchase orders…</Loading>}
      {data && (
        <section className="panel" aria-label="Purchase orders">
          <div className="table-toolbar">
            <label className="inline-field">
              Supplier{" "}
              <select
                name="supplier"
                value={supplierId}
                onChange={(event) => {
                  window.location.hash =
                    "/purchase-orders" +
                    (event.target.value
                      ? "?supplier=" + encodeURIComponent(event.target.value)
                      : "");
                }}
              >
                <option value="">All suppliers</option>
                {supplierId &&
                  !data.suppliers.some(
                    (supplier) => supplier.id === supplierId,
                  ) && <option value={supplierId}>Unknown supplier</option>}
                {data.suppliers.map((supplier) => (
                  <option value={supplier.id} key={supplier.id}>
                    {supplier.name}
                  </option>
                ))}
              </select>
            </label>
          </div>
          {data.orders.length ? (
            <Table
              title="Purchase order register"
              headers={[
                "Purchase order",
                "Supplier name",
                "Issued",
                "Currency",
                "Status",
              ]}
            >
              {data.orders.map((order) => (
                <tr key={order.id}>
                  <th scope="row">
                    <a className="record-link" href={`#${orderPath(order.id)}`}>
                      {order.po_number}
                    </a>
                  </th>
                  <td>
                    {data.suppliers.find(
                      (supplier) => supplier.id === order.supplier_id,
                    )?.name ?? order.supplier_id}
                  </td>
                  <td>
                    <DateValue value={order.issued_date} />
                  </td>
                  <td>{order.currency}</td>
                  <td>
                    <Status value={order.status} />
                  </td>
                </tr>
              ))}
            </Table>
          ) : (
            <Empty title="No purchase orders found" />
          )}
        </section>
      )}
    </>
  );
}

export function PurchaseOrderDetails({ id }: { id: string }) {
  const load = useCallback(
    (signal: AbortSignal) => orderDetails(id, signal),
    [id],
  );
  const { data, error, refresh } = useResource(load);
  return (
    <>
      <BackLink href="#/purchase-orders">Purchase Orders</BackLink>
      <PageHeader
        title={data?.order.po_number ?? "Purchase Order Details"}
        description={data?.supplier.name}
        action={data && <Status value={data.order.status} />}
      />
      {error && <ErrorNotice message={error} retry={refresh} />}
      {!data && !error && <Loading>Loading purchase order…</Loading>}
      {data && (
        <div className="stack">
          <section className="panel panel-body">
            <dl className="fact-grid">
              <div>
                <dt>Supplier</dt>
                <dd>
                  <a
                    href={`#/suppliers?supplier=${encodeURIComponent(data.supplier.id)}`}
                  >
                    {data.supplier.name}
                  </a>
                </dd>
              </div>
              <div>
                <dt>Issued</dt>
                <dd>
                  <DateValue value={data.order.issued_date} />
                </dd>
              </div>
              <div>
                <dt>Currency</dt>
                <dd>{data.order.currency}</dd>
              </div>
              <div>
                <dt>Goods receipts</dt>
                <dd>
                  <a href={`#/goods-receipts?order=${encodeURIComponent(id)}`}>
                    {data.receipts.length} recorded
                  </a>
                </dd>
              </div>
            </dl>
          </section>
          <section className="panel">
            <div className="panel-heading">
              <h2>Order lines</h2>
            </div>
            {data.lines.length ? (
              <Table
                title="Purchase order lines"
                headers={[
                  "Line reference",
                  "Item",
                  "Ordered quantity",
                  "Unit",
                  "Unit price",
                  "Goods receipts",
                ]}
              >
                {data.lines.map((line) => (
                  <tr key={line.id}>
                    <th scope="row">{line.line_reference}</th>
                    <td>{line.item_name}</td>
                    <td className="number">{quantity(line.quantity)}</td>
                    <td>{unitLabel(line.unit_of_measure)}</td>
                    <td className="number">
                      {amount(line.unit_price, data.order.currency)}
                    </td>
                    <td>
                      {
                        data.receipts.filter(
                          (entry) => entry.purchase_order_line_id === line.id,
                        ).length
                      }{" "}
                      recorded
                    </td>
                  </tr>
                ))}
              </Table>
            ) : (
              <Empty title="No order lines recorded" />
            )}
          </section>
          <section className="panel">
            <div className="panel-heading">
              <h2>Goods receipts</h2>
            </div>
            {data.receipts.length ? (
              <Table
                title="Receipts for this order"
                headers={[
                  "Receipt ID",
                  "PO line reference",
                  "Received quantity",
                  "Unit",
                  "Received on",
                ]}
              >
                {data.receipts.map((receipt) => {
                  const line = data.lines.find(
                    (item) => item.id === receipt.purchase_order_line_id,
                  );
                  return (
                    <tr key={receipt.id}>
                      <th scope="row">{receipt.id}</th>
                      <td>{line?.line_reference ?? "?"}</td>
                      <td className="number">
                        {quantity(receipt.received_quantity)}
                      </td>
                      <td>{unitLabel(line?.unit_of_measure)}</td>
                      <td>
                        <DateValue value={receipt.received_date} />
                      </td>
                    </tr>
                  );
                })}
              </Table>
            ) : (
              <Empty title="No goods receipts recorded for this order" />
            )}
          </section>
        </div>
      )}
    </>
  );
}

export function GoodsReceipts() {
  const { params } = useLocation();
  const orderId = params.get("order") ?? undefined;
  const load = useCallback(
    (signal: AbortSignal) => receiptRegister(signal, orderId),
    [orderId],
  );
  const { data, error, refresh } = useResource(load);
  const received = new Set(
    data?.receipts.map((receipt) => receipt.purchase_order_line_id),
  );
  const missing = data?.lines.filter((line) => !received.has(line.id));
  return (
    <>
      <PageHeader
        title="Goods Receipts"
        description={
          orderId && data
            ? `Receipts for ${data.orders[0]?.po_number ?? orderId}.`
            : "Inspect received quantities by purchase order line."
        }
        action={
          orderId && (
            <a className="button secondary" href="#/goods-receipts">
              Show all receipts
            </a>
          )
        }
      />
      {error && <ErrorNotice message={error} retry={refresh} />}
      {!data && !error && <Loading>Loading goods receipts…</Loading>}
      {data && (
        <div className="stack">
          <section className="panel">
            <div className="panel-heading">
              <h2>Recorded receipts</h2>
              <span>{data.receipts.length} receipts</span>
            </div>
            {data.receipts.length ? (
              <Table
                title="Goods receipt register"
                headers={[
                  "Receipt ID",
                  "Purchase order",
                  "PO line reference",
                  "Item",
                  "Supplier name",
                  "Received quantity",
                  "Unit",
                  "Received on",
                ]}
              >
                {data.receipts.map((receipt) => {
                  const line = data.lines.find(
                    (item) => item.id === receipt.purchase_order_line_id,
                  );
                  const order = data.orders.find(
                    (item) => item.id === line?.purchase_order_id,
                  );
                  const supplier = data.suppliers.find(
                    (item) => item.id === order?.supplier_id,
                  );
                  return (
                    <tr key={receipt.id}>
                      <th scope="row">{receipt.id}</th>
                      <td>
                        {order ? (
                          <a href={`#${orderPath(order.id)}`}>
                            {order.po_number}
                          </a>
                        ) : (
                          "—"
                        )}
                      </td>
                      <td>{line?.line_reference ?? "?"}</td>
                      <td>{line?.item_name ?? "—"}</td>
                      <td>{supplier?.name ?? "—"}</td>
                      <td className="number">
                        {quantity(receipt.received_quantity)}
                      </td>
                      <td>{unitLabel(line?.unit_of_measure)}</td>
                      <td>
                        <DateValue value={receipt.received_date} />
                      </td>
                    </tr>
                  );
                })}
              </Table>
            ) : (
              <Empty title="No goods receipts recorded" />
            )}
          </section>
          {!!missing?.length && (
            <section className="panel">
              <div className="panel-heading">
                <h2>Order lines without receipts</h2>
              </div>
              <Table
                title="Order lines without receipts"
                headers={[
                  "Purchase order",
                  "PO line reference",
                  "Item",
                  "Ordered quantity",
                  "Unit",
                ]}
              >
                {missing.map((line) => (
                  <tr key={line.id}>
                    <th scope="row">
                      <a href={`#${orderPath(line.purchase_order_id)}`}>
                        {data.orders.find(
                          (order) => order.id === line.purchase_order_id,
                        )?.po_number ?? line.purchase_order_id}
                      </a>
                    </th>
                    <td>{line.line_reference}</td>
                    <td>{line.item_name}</td>
                    <td className="number">{quantity(line.quantity)}</td>
                    <td>{unitLabel(line.unit_of_measure)}</td>
                  </tr>
                ))}
              </Table>
            </section>
          )}
        </div>
      )}
    </>
  );
}

export function Suppliers() {
  const { params } = useLocation();
  const selected = params.get("supplier");
  const { data, error, refresh } = useResource(api.suppliers);
  const suppliers = data?.filter(
    (supplier) => !selected || supplier.id === selected,
  );
  return (
    <>
      <PageHeader
        title="Suppliers"
        description="Look up supplier identities and purchase orders."
        action={
          selected && (
            <a className="button secondary" href="#/suppliers">
              Show all suppliers
            </a>
          )
        }
      />
      {error && <ErrorNotice message={error} retry={refresh} />}
      {!data && !error && <Loading>Loading suppliers…</Loading>}
      {data && (
        <section className="panel" aria-label="Suppliers">
          {suppliers?.length ? (
            <Table
              title="Supplier directory"
              headers={[
                "Supplier name",
                "Supplier ID",
                "VAT ID",
                "Address",
                "Purchase orders",
              ]}
            >
              {suppliers.map((supplier) => (
                <tr key={supplier.id}>
                  <th scope="row">{supplier.name}</th>
                  <td>{supplier.id}</td>
                  <td>{supplier.vat_id ?? "—"}</td>
                  <td>{supplier.address ?? "—"}</td>
                  <td>
                    <a
                      href={`#/purchase-orders?supplier=${encodeURIComponent(supplier.id)}`}
                      aria-label={`Orders for ${supplier.name}`}
                    >
                      View orders
                    </a>
                  </td>
                </tr>
              ))}
            </Table>
          ) : (
            <Empty title="No suppliers found" />
          )}
        </section>
      )}
    </>
  );
}
