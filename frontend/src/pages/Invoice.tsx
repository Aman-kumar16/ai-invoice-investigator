import { useCallback, useState } from "react";
import { FileText, RefreshCw } from "lucide-react";
import { orderPath } from "../app/location";
import { Dialog } from "../features/workbench/Dialog";
import { Investigation } from "../features/workbench/Investigation";
import { PdfPreview } from "../features/workbench/PdfPreview";
import { AuditHistory, Review } from "../features/workbench/Review";
import {
  BackLink,
  DateValue,
  ErrorNotice,
  Loading,
  PageHeader,
  Table,
} from "../features/workbench/ui";
import { useResource } from "../features/workbench/useResource";
import { Validation } from "../features/workbench/Validation";
import { ApiError } from "../lib/api/client";
import { api, jobActive, type InvoiceDetail } from "../lib/api/v1";
import { amount, quantity } from "../lib/formatting/amount";

const hasActiveJob = (invoice: InvoiceDetail) => jobActive(invoice.job?.status);

function InvoiceClaims({ invoice }: { invoice: InvoiceDetail }) {
  return (
    <section className="panel" aria-labelledby="claims-heading">
      <div className="panel-heading">
        <h2 id="claims-heading">Invoice claims</h2>
        <span>{invoice.file_name}</span>
      </div>
      <div className="panel-body">
        <dl className="fact-grid">
          <div>
            <dt>Supplier</dt>
            <dd>
              {invoice.supplier_id ? (
                <a
                  href={`#/suppliers?supplier=${encodeURIComponent(invoice.supplier_id)}`}
                >
                  {invoice.supplier_name ?? invoice.supplier_id}
                </a>
              ) : (
                (invoice.supplier_name ?? "—")
              )}
            </dd>
          </div>
          <div>
            <dt>Supplier VAT ID</dt>
            <dd>{invoice.supplier_vat_id ?? "—"}</dd>
          </div>
          <div>
            <dt>Purchase order</dt>
            <dd>
              {invoice.purchase_order_id ? (
                <a href={`#${orderPath(invoice.purchase_order_id)}`}>
                  {invoice.po_number ?? invoice.purchase_order_id}
                </a>
              ) : (
                (invoice.po_number ?? "—")
              )}
            </dd>
          </div>
          <div>
            <dt>Invoice date</dt>
            <dd>
              <DateValue value={invoice.invoice_date} />
            </dd>
          </div>
          <div>
            <dt>Payment due</dt>
            <dd>
              <DateValue value={invoice.due_date} />
            </dd>
          </div>
          <div>
            <dt>Currency</dt>
            <dd>{invoice.currency ?? "—"}</dd>
          </div>
        </dl>
      </div>
      {!!invoice.lines.length && (
        <Table
          title="Extracted invoice lines"
          headers={[
            "Order line",
            "Item",
            "Quantity",
            "Unit price",
            "VAT rate",
            "Net amount",
          ]}
        >
          {invoice.lines.map((line) => (
            <tr key={line.id}>
              <th scope="row">{line.po_line_reference ?? "—"}</th>
              <td>{line.item_name ?? "—"}</td>
              <td className="number">
                {quantity(line.quantity)} {line.unit_of_measure}
              </td>
              <td className="number">
                {amount(line.unit_price, invoice.currency)}
              </td>
              <td className="number">
                {line.vat_rate === null ? "—" : `${quantity(line.vat_rate)}%`}
              </td>
              <td className="number">
                {amount(line.net_amount, invoice.currency)}
              </td>
            </tr>
          ))}
        </Table>
      )}
      <div className="panel-footer claims-footer">
        {!!invoice.additional_charges.length && (
          <div>
            <h3>Additional charges</h3>
            <dl className="line-totals">
              {invoice.additional_charges.map((charge, index) => (
                <div key={index}>
                  <dt>{charge.description}</dt>
                  <dd>{amount(charge.amount, invoice.currency)}</dd>
                </div>
              ))}
            </dl>
          </div>
        )}
        <dl className="line-totals invoice-totals">
          <div>
            <dt>Net</dt>
            <dd>{amount(invoice.net_amount, invoice.currency)}</dd>
          </div>
          <div>
            <dt>Tax</dt>
            <dd>{amount(invoice.tax_amount, invoice.currency)}</dd>
          </div>
          <div>
            <dt>Gross</dt>
            <dd>{amount(invoice.gross_amount, invoice.currency)}</dd>
          </div>
        </dl>
      </div>
    </section>
  );
}

export function Invoice({ id }: { id: string }) {
  const load = useCallback(
    (signal: AbortSignal) => api.invoice(id, signal),
    [id],
  );
  const loadPdf = useCallback(
    (signal: AbortSignal) => api.document(id, signal),
    [id],
  );
  const { data: invoice, error, refresh } = useResource(load, hasActiveJob);
  const [showPdf, setShowPdf] = useState(false);
  const [busy, setBusy] = useState(false);
  const [commandError, setCommandError] = useState("");
  const job = invoice?.job;
  const isInvestigation = job?.job_type === "investigation";
  const stage = isInvestigation ? "Investigation" : "Invoice processing";
  async function run(command: (invoiceId: string) => Promise<unknown>) {
    setBusy(true);
    setCommandError("");
    try {
      await command(id);
      setShowPdf(false);
      refresh(true);
    } catch (failure) {
      setCommandError(
        failure instanceof Error ? failure.message : "The request failed.",
      );
      if (
        failure instanceof ApiError &&
        (failure.status === 409 || failure.status === 404)
      )
        refresh();
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <BackLink href="#/invoices">Invoice Register</BackLink>
      <PageHeader
        title={invoice?.invoice_number ?? "Invoice Details"}
        description={invoice?.file_name}
        action={
          invoice && (
            <button
              className="button secondary"
              onClick={() => setShowPdf(true)}
            >
              <FileText size={17} aria-hidden="true" /> View original PDF
            </button>
          )
        }
      />
      {error && <ErrorNotice message={error} retry={refresh} />}
      {!invoice && !error && <Loading>Loading invoice details…</Loading>}
      {invoice && (
        <>
          {commandError && <ErrorNotice message={commandError} />}
          {jobActive(job?.status) && (
            <Loading>
              {stage} {job?.status === "queued" ? "queued…" : "in progress…"}
            </Loading>
          )}
          {job?.status === "failed" && (
            <div className="job-failure">
              <ErrorNotice message={job.error ?? `${stage} failed.`} />
              <button
                className="button secondary"
                disabled={busy}
                onClick={() => void run(api.retry)}
              >
                <RefreshCw size={16} aria-hidden="true" />{" "}
                {busy
                  ? "Retrying…"
                  : isInvestigation
                    ? "Retry investigation"
                    : "Retry invoice processing"}
              </button>
            </div>
          )}
          <div className="stack">
            {invoice.validation_results && <InvoiceClaims invoice={invoice} />}
            <div className="detail-layout">
              <div className="stack">
                <Validation invoice={invoice} />
                <Investigation
                  invoice={invoice}
                  busy={busy}
                  onInvestigate={() => void run(api.investigate)}
                />
              </div>
              <div className="stack">
                <Review
                  invoice={invoice}
                  busy={busy}
                  onUpdated={() => refresh(true)}
                  onConflict={refresh}
                />
                <AuditHistory events={invoice.audit_events} />
              </div>
            </div>
          </div>
          {showPdf && (
            <Dialog
              title="Original invoice PDF"
              onClose={() => setShowPdf(false)}
              wide
            >
              <PdfPreview load={loadPdf} fileName={invoice.file_name} />
            </Dialog>
          )}
        </>
      )}
    </>
  );
}
