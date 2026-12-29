import { request, requestPdf } from "./client";
import type { components } from "./v1.generated";

type Schema = components["schemas"];
export type JobStatus = Schema["JobStatus"];
export type Sample = Schema["SampleInfo"];
export type RegisterEntry = Schema["RegisterEntry"];
export type Supplier = Schema["SupplierResponse"];
export type Order = Schema["PurchaseOrderResponse"];
export type OrderLine = Schema["PurchaseOrderLineResponse"];
export type Receipt = Schema["GoodsReceiptResponse"];
export type Decision = Schema["DecisionRequest"];
export type Evidence = Schema["Evidence"];
export type AuditEvent = Schema["AuditEventResponse"];
export type ValidationCheck = {
  check: string;
  status: "failed" | "passed" | "skipped";
  message: string;
  invoice_line_id?: string;
  expected?: string;
  actual?: string;
  original_invoice_id?: string;
  original_validation_status?: Schema["ValidationStatus"];
  original_approval_status?: Schema["ApprovalStatus"];
  prior_invoices?: {
    invoice_id: string;
    invoice_number: string | null;
    approval_status: Schema["ApprovalStatus"];
    quantity: string;
  }[];
};
export type InvoiceDetail = Omit<
  Schema["InvoiceDetail"],
  "validation_results"
> & {
  validation_results: ValidationCheck[] | null;
};

const segment = encodeURIComponent;
export const invoiceApiPath = (id: string) => "/invoices/" + segment(id);

function post<T>(path: string, body?: object) {
  return request<T>(
    path,
    body
      ? {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        }
      : { method: "POST" },
  );
}

export const api = {
  register: (signal: AbortSignal) =>
    request<RegisterEntry[]>("/invoices", { signal }),
  invoice: (id: string, signal: AbortSignal) =>
    request<InvoiceDetail>(invoiceApiPath(id), { signal }),
  document: (id: string, signal: AbortSignal) =>
    requestPdf(invoiceApiPath(id) + "/document", signal),
  samples: (signal: AbortSignal) =>
    request<Sample[]>("/invoice-samples", { signal }),
  samplePdf: (id: string, signal: AbortSignal) =>
    requestPdf("/invoice-samples/" + segment(id), signal),
  submit: (sample_id: string) =>
    post<Schema["SubmissionResponse"]>("/invoices", { sample_id }),
  investigate: (id: string) =>
    post<Schema["SubmissionResponse"]>(invoiceApiPath(id) + "/investigate"),
  retry: (id: string) =>
    post<Schema["SubmissionResponse"]>(invoiceApiPath(id) + "/retry"),
  decide: (id: string, decision: Decision) =>
    post<Schema["DecisionResponse"]>(
      invoiceApiPath(id) + "/decision",
      decision,
    ),
  suppliers: (signal: AbortSignal) =>
    request<Supplier[]>("/suppliers", { signal }),
  supplier: (id: string, signal: AbortSignal) =>
    request<Supplier>("/suppliers/" + segment(id), { signal }),
  orders: (signal: AbortSignal, supplier?: string) =>
    request<Order[]>(
      "/purchase-orders" +
        (supplier ? "?supplier_id=" + segment(supplier) : ""),
      { signal },
    ),
  order: (id: string, signal: AbortSignal) =>
    request<Order>("/purchase-orders/" + segment(id), { signal }),
  orderLines: (id: string, signal: AbortSignal) =>
    request<OrderLine[]>("/purchase-orders/" + segment(id) + "/lines", {
      signal,
    }),
  receipts: (signal: AbortSignal, order?: string) =>
    request<Receipt[]>(
      "/goods-receipts" + (order ? "?purchase_order_id=" + segment(order) : ""),
      { signal },
    ),
};

export function jobActive(status: JobStatus | null | undefined) {
  return status === "queued" || status === "processing";
}
