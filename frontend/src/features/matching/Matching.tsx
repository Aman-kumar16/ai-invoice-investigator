import type { Invoice } from "../../lib/api/invoices";
import { amount } from "../../lib/formatting/amount";
const issueLabels = {
  price_mismatch: "Unit price mismatch",
  quantity_mismatch: "Quantity mismatch",
  missing_receipt: "Missing goods receipt",
  invalid_order: "Missing or invalid purchase order",
  duplicate_invoice: "Possible duplicate invoice",
  unexpected_charge: "Unexpected charge",
  review: "Review required",
};

export function Matching({
  result,
  currency,
  onOpen,
}: {
  result: NonNullable<Invoice["matching"]>;
  currency: string | null;
  onOpen: (id: string) => void;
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
        const relatedId = issue.related_invoice_id;
        const format = (value: string | null) =>
          issue.kind === "price_mismatch" || issue.kind === "unexpected_charge"
            ? amount(value, currency)
            : (value ?? "Unavailable");
        return (
          <div key={index} className="issue">
            <strong>
              {issueLabels[issue.kind]}
              {issue.line_number && " / Line " + issue.line_number}
            </strong>
            <p>{issue.message}</p>
            {relatedId && (
              <button
                className="underline mt-2"
                onClick={() => onOpen(relatedId)}
              >
                View related invoice
              </button>
            )}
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
