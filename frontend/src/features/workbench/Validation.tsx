import { invoicePath, setParams, useLocation } from "../../app/location";
import { type InvoiceDetail, type ValidationCheck } from "../../lib/api/v1";
import { amount, quantity } from "../../lib/formatting/amount";
import { Empty, label, Status, Table } from "./ui";

const checkNames: Record<string, string> = {
  supplier_vat_id: "Supplier VAT ID",
  purchase_order: "Purchase order reference",
  purchase_order_ownership: "Purchase order supplier",
  purchase_order_line: "Purchase order line",
  ordered_quantity: "Cumulative quantity vs ordered",
  received_quantity: "Cumulative quantity vs received",
  unexpected_charges: "Unexpected charges",
  line_po_line_reference_present: "Line reference present",
  line_vat_rate_present: "Line VAT rate present",
  invoice_tax: "Tax reconciliation",
  invoice_net: "Net total reconciliation",
  invoice_gross: "Gross total reconciliation",
};

const moneyChecks = new Set([
  "unit_price",
  "unexpected_charges",
  "line_net",
  "invoice_net",
  "invoice_tax",
  "invoice_gross",
]);
const keyChecks = new Set([
  "supplier_vat_id",
  "purchase_order",
  "purchase_order_ownership",
  "purchase_order_line",
  "currency_match",
  "item_match",
  "unit_of_measure_match",
  "ordered_quantity",
  "received_quantity",
  "duplicate_invoice",
  ...moneyChecks,
]);
const quantityChecks = new Set([
  "ordered_quantity",
  "received_quantity",
  "positive_quantity",
]);

export function checkName(code: string) {
  return checkNames[code] ?? label(code);
}

function References({ check }: { check: ValidationCheck }) {
  return (
    <>
      {check.original_invoice_id && (
        <div className="reference-note">
          <a href={`#${invoicePath(check.original_invoice_id)}`}>
            Original invoice
          </a>
          {check.original_validation_status && (
            <Status value={check.original_validation_status} />
          )}
          {check.original_approval_status && (
            <Status value={check.original_approval_status} />
          )}
        </div>
      )}
      {!!check.prior_invoices?.length && (
        <details className="reference-note">
          <summary>Prior billing ({check.prior_invoices.length})</summary>
          <ul>
            {check.prior_invoices.map((prior, index) => (
              <li key={`${prior.invoice_id}-${index}`}>
                <a href={`#${invoicePath(prior.invoice_id)}`}>
                  {prior.invoice_number ?? "Prior invoice"}
                </a>{" "}
                <span className="number">{quantity(prior.quantity)}</span>{" "}
                <Status value={prior.approval_status} />
              </li>
            ))}
          </ul>
        </details>
      )}
    </>
  );
}

export function Validation({ invoice }: { invoice: InvoiceDetail }) {
  const { path, params } = useLocation();
  const checks = invoice.validation_results ?? [];
  const failed = checks.filter((check) => check.status === "failed").length;
  const passed = checks.filter((check) => check.status === "passed").length;
  const skipped = checks.filter((check) => check.status === "skipped").length;
  const filter = params.get("checks") ?? (failed ? "failed" : "key");
  const displayed = checks
    .map((check, index) => ({ check, index }))
    .filter(
      ({ check }) =>
        filter === "all" ||
        (filter === "key"
          ? keyChecks.has(check.check)
          : filter === check.status),
    );
  return (
    <section className="panel" aria-labelledby="validation-heading">
      <div className="panel-heading">
        <h2 id="validation-heading">Validation</h2>
        <Status value={invoice.validation_status} />
      </div>
      {checks.length ? (
        <>
          <div className="table-toolbar">
            <div className="actions" aria-label="Validation check counts">
              <Status value="failed" text={`${failed} failed`} />
              <Status value="passed" text={`${passed} passed`} />
              <Status value="skipped" text={`${skipped} skipped`} />
            </div>
            <label className="inline-field">
              Check status{" "}
              <select
                name="check-status"
                value={filter}
                onChange={(event) => {
                  params.set("checks", event.target.value);
                  setParams(path, params);
                }}
              >
                <option value="key">Key checks</option>
                <option value="all">All checks</option>
                <option value="failed">Failed</option>
                <option value="passed">Passed</option>
                <option value="skipped">Skipped</option>
              </select>
            </label>
          </div>
          {displayed.length ? (
            <Table
              title="Validation checks"
              headers={["Check", "Expected", "Actual", "Result"]}
            >
              {displayed.map(({ check, index }) => {
                const line = invoice.lines.find(
                  (item) => item.id === check.invoice_line_id,
                );
                const monetary = moneyChecks.has(check.check);
                const quantitative = quantityChecks.has(check.check);
                return (
                  <tr key={index} data-check-status={check.status}>
                    <th scope="row">
                      {checkName(check.check)}
                      {line && (
                        <small className="cell-note">
                          {line.po_line_reference
                            ? `Line ${line.po_line_reference}`
                            : "Invoice line"}
                          {line.item_name && ` · ${line.item_name}`}
                        </small>
                      )}
                      <p className="cell-note">{check.message}</p>
                      <References check={check} />
                    </th>
                    <td
                      className={
                        monetary || quantitative ? "number" : undefined
                      }
                    >
                      {monetary
                        ? amount(check.expected, invoice.currency)
                        : quantitative
                          ? quantity(check.expected)
                          : (check.expected ?? "—")}
                    </td>
                    <td
                      className={
                        monetary || quantitative ? "number" : undefined
                      }
                    >
                      {monetary
                        ? amount(check.actual, invoice.currency)
                        : quantitative
                          ? quantity(check.actual)
                          : (check.actual ?? "—")}
                    </td>
                    <td>
                      <Status value={check.status} />
                    </td>
                  </tr>
                );
              })}
            </Table>
          ) : (
            <Empty title="No checks match this filter" />
          )}
        </>
      ) : (
        <div className="panel-body">
          <p>
            {invoice.validation_status === "failed"
              ? "Validation stopped before checks could be recorded."
              : "Validation checks will appear after invoice processing."}
          </p>
        </div>
      )}
    </section>
  );
}
