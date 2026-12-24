import { InvoiceStatus } from "./InvoiceStatus";
import { Matching } from "../matching/Matching";
import { InvoiceFields } from "./InvoiceFields";
import { ReviewPanel, type ReviewActions } from "../review/ReviewPanel";
import { AuditHistory } from "../review/AuditHistory";
import {
  InvestigationPanel,
  type InvestigationActions,
} from "../investigation/InvestigationPanel";
import { useEffect, useRef } from "react";
import { X, LoaderCircle, TriangleAlert } from "lucide-react";
import type { Invoice } from "../../lib/api/invoices";

export function InvoiceDetails({
  invoice,
  investigation,
  review,
  offline,
  close,
}: {
  invoice: Invoice;
  close: () => void;
  investigation: InvestigationActions;
  review: ReviewActions;
  offline: string;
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
        <InvoiceStatus invoice={invoice} />
        {(status === "processing" || status === "queued") && (
          <>
            <LoaderCircle className="motion-safe:animate-spin" size={17} />
            Processing your invoice…
          </>
        )}
      </div>
      {error && <p className="error">{error}</p>}
      {offline && (
        <p className="error" role="alert">
          {offline}
        </p>
      )}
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
            <Matching
              result={invoice.matching}
              currency={data.currency}
              onOpen={review.onOpen}
            />
          )}
          {(invoice.investigation ||
            (invoice.matching?.status === "hold" &&
              !invoice.review.replaced_by &&
              invoice.review.decision === "pending")) && (
            <InvestigationPanel
              job={invoice.investigation}
              mode={invoice.matching?.investigation_mode}
              historical={
                invoice.matching?.status !== "hold" ||
                invoice.review.decision !== "pending"
              }
              {...investigation}
            />
          )}
        </>
      )}
      <ReviewPanel invoice={invoice} {...review} />
      <AuditHistory history={invoice.review.history} />
      {data && <InvoiceFields data={data} supplierId={supplier_id} />}
    </dialog>
  );
}
