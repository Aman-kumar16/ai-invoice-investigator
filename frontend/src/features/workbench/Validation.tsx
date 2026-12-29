import { invoicePath, setParams, useLocation } from "../../app/location";
import { type InvoiceDetail, type ValidationCheck } from "../../lib/api/v1";
import { amount, quantity, unitLabel } from "../../lib/formatting/amount";
import { Empty, label, Status, Table } from "./ui";

const checkNames: Record<string, string> = {
  currency: "Invoice currency present",
  currency_match: "Currency matches purchase order",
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
  "positive_quantity",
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

const invoiceFields = [
  "invoice_number",
  "invoice_date",
  "supplier_name",
  "currency",
  "net_amount",
  "tax_amount",
  "gross_amount",
] as const;
const lineFields = [
  "po_line_reference",
  "item_name",
  "quantity",
  "unit_of_measure",
  "unit_price",
  "net_amount",
  "vat_rate",
] as const;

export function comparison(check: ValidationCheck, invoice: InvoiceDetail) {
  const line = invoice.lines.find((item) => item.id === check.invoice_line_id);
  const code = check.check;
  const invoiceField = invoiceFields.find((field) => field === code);
  const lineField = lineFields.find(
    (field) => `line_${field}_present` === code,
  );
  if (invoiceField || lineField) {
    const field = invoiceField ?? lineField;
    const value = invoiceField
      ? invoice[invoiceField]
      : lineField
        ? line?.[lineField]
        : undefined;
    return {
      expected: "Present",
      actual:
        field === "unit_of_measure"
          ? unitLabel(value)
          : field === "net_amount" ||
              field === "gross_amount" ||
              field === "tax_amount" ||
              field === "unit_price"
            ? amount(value, invoice.currency)
            : (value ?? "—"),
    };
  }
  if (code === "invoice_lines")
    return {
      expected: "At least 1 line",
      actual: String(invoice.lines.length),
    };
  if (code === "duplicate_invoice")
    return {
      expected: check.status === "skipped" ? "N/A" : "Unique invoice number",
      actual:
        check.status === "skipped"
          ? "N/A"
          : check.original_invoice_id
            ? "Duplicate found"
            : "No duplicate found",
    };
  if (code === "unexpected_charges" && check.actual == null)
    return { expected: "No unexpected charges", actual: "None" };
  const format = (value: string) =>
    moneyChecks.has(code)
      ? amount(value, invoice.currency)
      : quantityChecks.has(code)
        ? quantity(value)
        : code === "unit_of_measure_match"
          ? unitLabel(value)
          : value;
  const expected =
    check.expected != null
      ? format(check.expected)
      : check.status === "skipped" || code === "extraction_warning"
        ? "N/A"
        : ((
            {
              supplier_vat_id: "VAT ID in supplier records",
              purchase_order: "PO number in order records",
              purchase_order_ownership:
                invoice.supplier_id ?? "Verified supplier",
              purchase_order_line: "Line reference on the purchase order",
              positive_quantity: "Greater than 0",
              unexpected_charges: "No unexpected charges",
            } as Record<string, string>
          )[code] ?? "—");
  const actual =
    check.actual != null
      ? format(check.actual)
      : code === "purchase_order_ownership" && check.status === "passed"
        ? (invoice.supplier_id ?? "—")
        : code === "purchase_order_ownership" && check.status === "failed"
          ? "Different supplier"
          : code === "extraction_warning" ||
              (check.status === "skipped" &&
                [
                  "ordered_quantity",
                  "received_quantity",
                  "purchase_order_ownership",
                ].includes(code))
            ? "N/A"
            : "—";
  return { expected, actual };
}

function checkMessage(check: ValidationCheck, invoice: InvoiceDetail) {
  if (check.status !== "skipped") return check.message;
  switch (check.check) {
    case "purchase_order_ownership":
      return "A purchase order and a verified supplier are required to compare ownership.";
    case "duplicate_invoice":
      return "A verified supplier and invoice number are required to check for duplicates.";
    case "currency_match":
      return "The verified purchase order and invoice must both have a currency.";
    case "purchase_order_line":
      return "No verified purchase order is available for this line.";
    case "item_match":
      return "A matched purchase order line and invoice item description are required.";
    case "unit_of_measure_match":
      return "A matched purchase order line and invoice unit are required.";
    case "unit_price":
      return "A matched purchase order line, matching currencies and units, and an invoice price are required.";
    case "positive_quantity":
      return "The invoice line has no quantity.";
    case "line_net":
      return "Invoice line quantity, unit price, and net amount are required.";
    case "ordered_quantity":
    case "received_quantity":
      return invoice.validation_results?.some(
        (item) =>
          item.check === "duplicate_invoice" && item.status === "failed",
      )
        ? check.message
        : "A matched purchase order line, positive quantity, and compatible unit are required.";
    case "invoice_net":
      return "The invoice needs a stated net total and a net amount on every line.";
    case "invoice_gross":
      return "The invoice net, tax, and gross totals are required.";
    case "invoice_tax":
      return check.message.includes("charge")
        ? check.message
        : "The invoice tax total and each line’s net amount and VAT rate are required.";
    default:
      return check.message;
  }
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
  const [expanded, setExpanded] = useState(false);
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
            {displayed.length > 5 && (
              <button
                className="button secondary"
                aria-expanded={expanded}
                onClick={() => setExpanded(!expanded)}
              >
                {expanded ? "Collapse checks" : "Expand checks"}
              </button>
            )}
          </div>
          {displayed.length ? (
            <Table
              title="Validation checks"
              headers={["Check", "Expected", "Actual", "Result"]}
              limited={displayed.length > 5 && !expanded}
            >
              {displayed.map(({ check, index }) => {
                const line = invoice.lines.find(
                  (item) => item.id === check.invoice_line_id,
                );
                const { expected, actual } = comparison(check, invoice);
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
                      <p className="cell-note">
                        {checkMessage(check, invoice)}
                      </p>
                      <References check={check} />
                    </th>
                    <td>{expected}</td>
                    <td>{actual}</td>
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
import { useState } from "react";
