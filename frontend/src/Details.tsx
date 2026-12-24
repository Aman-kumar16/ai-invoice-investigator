import {
  InvestigationPanel,
  type InvestigationActions,
} from "./InvestigationPanel";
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
  const { status, matching, warnings } = invoice;
  if (status !== "completed")
    return <span className={"badge " + status}>{status}</span>;
  if (matching?.status === "hold")
    return <span className="badge failed">On hold</span>;
  if (matching?.status === "review" || warnings.length)
    return <span className="badge warning">Needs review</span>;
  if (matching?.status === "matched")
    return <span className="badge completed">Matched</span>;
  return <span className="badge">Extracted</span>;
}

const issueLabels = {
  price_mismatch: "Unit price mismatch",
  quantity_mismatch: "Quantity mismatch",
  missing_receipt: "Missing goods receipt",
  review: "Review required",
};

export function Matching({
  result,
  currency,
}: {
  result: NonNullable<Invoice["matching"]>;
  currency: string | null;
}) {
  return (
    <section className="matching">
      <h3>Three-way match</h3>
      <dl className="grid gap-3 grid-cols-2 mt-3">
        <div>
          <dt>Purchase order</dt>
          <dd>{result.po_number ?? "Unavailable"}</dd>
        </div>
        <div>
          <dt>Goods receipts</dt>
          <dd>{result.receipt_ids.join(", ") || "None linked"}</dd>
        </div>
      </dl>
      {result.status === "matched" && (
        <p className="mt-3">
          Prices and quantities match. Approval is a separate step.
        </p>
      )}
      {result.issues.map((issue, index) => {
        const format = (value: string | null) =>
          issue.kind === "price_mismatch"
            ? amount(value, currency)
            : (value ?? "Unavailable");
        return (
          <div key={index} className="issue">
            <strong>
              {issueLabels[issue.kind]}
              {issue.line_number && " / Line " + issue.line_number}
            </strong>
            <p>{issue.message}</p>
            {(issue.actual != null ||
              issue.expected != null ||
              issue.net_delta != null) && (
              <dl className="flex flex-wrap gap-x-6 gap-y-2 mt-2">
                <div>
                  <dt>
                    {issue.kind === "quantity_mismatch"
                      ? "Remaining billable"
                      : "Expected"}
                  </dt>
                  <dd>{format(issue.expected)}</dd>
                </div>
                <div>
                  <dt>Invoiced</dt>
                  <dd>{format(issue.actual)}</dd>
                </div>
                {issue.net_delta != null && (
                  <div>
                    <dt>Net difference</dt>
                    <dd>{amount(issue.net_delta, currency)}</dd>
                  </div>
                )}
              </dl>
            )}
          </div>
        );
      })}
    </section>
  );
}

export function Details({
  invoice,
  investigation,
  close,
}: {
  invoice: Invoice;
  close: () => void;
  investigation: InvestigationActions;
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
            Processing your invoice…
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
          {invoice.matching && (
            <Matching result={invoice.matching} currency={data.currency} />
          )}
          {invoice.matching?.status === "hold" && (
            <InvestigationPanel
              job={invoice.investigation}
              {...investigation}
            />
          )}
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
