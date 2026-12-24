import type { Invoice } from "../../lib/api/invoices";
export function InvoiceStatus({ invoice }: { invoice: Invoice }) {
  const { status, matching, warnings, review } = invoice;
  if (status !== "completed")
    return <span className={"badge " + status}>{status}</span>;
  if (review.decision !== "pending") {
    const tone = { approved: "completed", rejected: "failed", superseded: "" };
    return (
      <span className={"badge " + tone[review.decision]}>
        {review.decision}
      </span>
    );
  }
  if (review.resolution === "awaiting_action")
    return <span className="badge warning">Awaiting action</span>;
  if (review.resolution === "resolved")
    return <span className="badge completed">Resolved</span>;
  if (matching?.status === "hold")
    return <span className="badge failed">On hold</span>;
  if (matching?.status === "review" || warnings.length)
    return <span className="badge warning">Needs review</span>;
  if (matching?.status === "matched")
    return <span className="badge completed">Matched</span>;
  return <span className="badge">Extracted</span>;
}
