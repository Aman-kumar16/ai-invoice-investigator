import { useEffect, useRef } from "react";
import { X, LoaderCircle, TriangleAlert } from "lucide-react";
import type { Invoice } from "./api";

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

export function Status({ invoice }: { invoice: Invoice }) {
  const { status, warnings } = invoice;
  const label =
    status === "completed" && warnings.length ? "Check details" : status;
  return (
    <span
      className={"badge " + (label === "Check details" ? "warning" : status)}
    >
      {label}
    </span>
  );
}

export function Details({
  invoice,
  close,
}: {
  invoice: Invoice;
  close: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const dialog = ref.current!;
    dialog.showModal();
    return () => dialog.close();
  }, []);
  const { filename, status, error, data, supplier_id, warnings } = invoice;
  return (
    <dialog aria-labelledby="invoice-title" ref={ref} onCancel={close}>
      <div className="flex items-start justify-between gap-4 mb-5">
        <div className="min-w-0">
          <span className="eyebrow">Invoice details</span>
          <h2 id="invoice-title">{data?.invoice_number || filename}</h2>
          {data?.invoice_number && <p>{filename}</p>}
        </div>
        <button className="icon" aria-label="Close invoice" onClick={close}>
          <X size={20} />
        </button>
      </div>
      <div role="status" className="flex flex-wrap gap-3 items-center">
        <Status invoice={invoice} />
        {(status === "processing" || status === "queued") && (
          <>
            <LoaderCircle className="motion-safe:animate-spin" size={17} />
            Reading your invoice…
          </>
        )}
      </div>
      {error && <p className="error">{error}</p>}
      {warnings.length > 0 && (
        <div className="warnings">
          {warnings.map((warning, i) => (
            <div className="flex items-start gap-2" key={i}>
              <TriangleAlert className="shrink-0 mt-0.5" size={15} />
              {warning}
            </div>
          ))}
        </div>
      )}
      {data && (
        <>
          <dl className="grid gap-4 sm:grid-cols-2 my-6">
            {Object.entries({
              Supplier: data.supplier_name,
              "Supplier match": supplier_id || "No match",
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
      )}
    </dialog>
  );
}
