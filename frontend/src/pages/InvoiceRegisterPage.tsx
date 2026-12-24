import { LoaderCircle, RotateCw } from "lucide-react";
import { Intake } from "../features/upload/Intake";
import { InvoiceList } from "../features/invoices/InvoiceList";
import { InvoiceDetails } from "../features/invoices/InvoiceDetails";
import { useInvoiceRegister } from "../features/invoices/useInvoiceRegister";

export function InvoiceRegisterPage() {
  const {
    invoices,
    selected,
    error,
    offline,
    submittingUpload,
    busy,
    submitUpload,
    refreshList,
    openInvoice,
    closeInvoice,
    investigation,
    review,
  } = useInvoiceRegister();
  return (
    <main className="wrap">
      <h1>Invoice register</h1>
      <p className="subtitle">
        Check invoices against purchase orders and goods receipts.
      </p>
      {offline && (
        <div
          role="alert"
          className="error flex gap-2 justify-between flex-wrap"
        >
          {offline}
          <button
            className="inline-flex gap-1 items-center"
            onClick={refreshList}
          >
            <RotateCw size={15} />
            Retry
          </button>
        </div>
      )}
      <Intake
        disabled={!invoices || busy || !!offline}
        onSubmit={submitUpload}
      />
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {submittingUpload && (
        <p className="flex items-center gap-2 my-3" role="status">
          <LoaderCircle size={16} className="motion-safe:animate-spin" />
          Submitting invoice…
        </p>
      )}

      <InvoiceList
        invoices={invoices}
        offline={!!offline}
        refreshingBlocked={busy}
        onRefresh={refreshList}
        onOpen={openInvoice}
      />
      {selected && investigation && review && (
        <InvoiceDetails
          key={selected.id}
          invoice={selected}
          review={review}
          offline={offline}
          investigation={investigation}
          close={closeInvoice}
        />
      )}
    </main>
  );
}
