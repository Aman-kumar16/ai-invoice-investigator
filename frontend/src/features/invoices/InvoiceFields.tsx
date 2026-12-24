import type { Invoice } from "../../lib/api/invoices";
import { amount } from "../../lib/formatting/amount";

export function InvoiceFields({
  data,
  supplierId,
}: {
  data: NonNullable<Invoice["data"]>;
  supplierId: Invoice["supplier_id"];
}) {
  return (
    <>
      {" "}
      <dl className="grid gap-4 sm:grid-cols-2 my-6">
        {Object.entries({
          Supplier: data.supplier_name,
          "Supplier match": supplierId || "No match",
          "VAT ID": data.supplier_vat_id,
          Buyer: data.buyer_name,
          "Purchase order": data.po_number,
          Currency: data.currency,
          "Invoice date": data.invoice_date,
          "Due date": data.payment_due_date,
        }).map(([label, value]) => (
          <div key={label}>
            <dt>{label}</dt>
            <dd>{value || "—"}</dd>
          </div>
        ))}
      </dl>
      <h3>Line items</h3>
      {data.lines.length === 0 ? (
        <p>No line items extracted.</p>
      ) : (
        data.lines.map((line, i) => (
          <div key={i} className="line">
            <div>
              <strong>{line.description || "Item " + (i + 1)}</strong>
              <p>
                {line.quantity ?? "—"} {line.unit} ×{" "}
                {amount(line.unit_price, data.currency)} · VAT{" "}
                {line.vat_rate ? line.vat_rate + "%" : "—"}{" "}
                {line.po_line_number && "· PO line " + line.po_line_number}
              </p>
            </div>
            <strong>{amount(line.net_amount, data.currency)}</strong>
          </div>
        ))
      )}
      {!!data.charges?.length && (
        <>
          <h3 className="mt-4">Extra charges</h3>
          {data.charges.map((charge, index) => (
            <div className="line" key={index}>
              <div>
                <strong>{charge.reason || "Reason unavailable"}</strong>
                {charge.line_number && <p>PO line {charge.line_number}</p>}
              </div>
              <strong>{amount(charge.amount, data.currency)}</strong>
            </div>
          ))}
        </>
      )}
      <dl className="totals">
        {Object.entries({
          Net: data.net_total,
          VAT: data.vat_total,
          Total: data.gross_total,
        }).map(([label, value]) => (
          <div key={label} className="flex justify-between">
            <dt>{label}</dt>
            <dd>{amount(value, data.currency)}</dd>
          </div>
        ))}
      </dl>
    </>
  );
}
