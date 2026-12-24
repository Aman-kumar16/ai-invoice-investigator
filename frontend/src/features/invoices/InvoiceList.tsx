import type { Invoice } from "../../lib/api/invoices";
import { amount } from "../../lib/formatting/amount";
import { InvoiceStatus } from "./InvoiceStatus";
import { ChevronRight, Files, RotateCw } from "lucide-react";
type Props = {
  invoices: Invoice[] | null;
  refreshingBlocked: boolean;
  offline: boolean;
  onRefresh: () => void;
  onOpen: (id: string) => void;
};
export function InvoiceList({
  invoices,
  refreshingBlocked,
  offline,
  onRefresh,
  onOpen,
}: Props) {
  return (
    <section className="register">
      <div className="flex justify-between items-center mb-4">
        <h2 className="flex gap-2 items-center">
          Session invoices{" "}
          <span className="count">{invoices?.length ?? 0}</span>
        </h2>
        <button
          className="icon"
          aria-label="Refresh invoices"
          disabled={refreshingBlocked}
          onClick={onRefresh}
        >
          <RotateCw size={17} />
        </button>
      </div>
      {!invoices && !offline && <p role="status">Loading invoices…</p>}
      {invoices?.length === 0 && (
        <div className="empty flex items-center justify-center gap-3">
          <Files size={24} />
          <p>Your uploaded and sample invoices will appear here.</p>
        </div>
      )}
      {!!invoices?.length && (
        <div className="table-box">
          <div className="row labels" aria-hidden="true">
            <span>Invoice</span>
            <span>Supplier</span>
            <span>Total</span>
            <span>Status</span>
          </div>
          {invoices.map((item) => (
            <button
              key={item.id}
              className="row"
              onClick={() => onOpen(item.id)}
            >
              <div>
                <strong>{item.data?.invoice_number || item.filename}</strong>
                <small>
                  {new Date(item.created_at).toLocaleString("en-GB", {
                    dateStyle: "medium",
                    timeStyle: "short",
                  })}
                </small>
              </div>
              <span>{item.data?.supplier_name || "—"}</span>
              <span>{amount(item.data?.gross_total, item.data?.currency)}</span>
              <InvoiceStatus invoice={item} />
              <ChevronRight size={17} />
            </button>
          ))}
        </div>
      )}
    </section>
  );
}
