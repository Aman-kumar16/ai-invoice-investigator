import type { Invoice, ReviewRequest } from "../../lib/api/invoices";
import { ReviewForm } from "./ReviewForm";

export type ReviewActions = {
  onReview: (request: ReviewRequest) => Promise<boolean>;
  onReplace: (file: File) => Promise<boolean>;
  onOpen: (id: string) => void;
  submitting: boolean;
  disabled: boolean;
  error: string;
};

export function ReviewPanel({
  invoice,
  onOpen,
  ...actions
}: ReviewActions & { invoice: Invoice }) {
  const { review, status, investigation, matching } = invoice;
  const busy =
    investigation?.status === "queued" ||
    investigation?.status === "processing";
  const completed = status === "completed";
  if (!completed && !review.replaces) return null;
  return (
    <section className="review" aria-labelledby="review-heading">
      <h3 id="review-heading">Human review</h3>
      <div className="flex flex-wrap gap-4 text-sm">
        {review.replaces && (
          <button
            className="underline"
            onClick={() => onOpen(review.replaces!)}
          >
            View original invoice
          </button>
        )}
        {review.replaced_by && (
          <button
            className="underline"
            onClick={() => onOpen(review.replaced_by!)}
          >
            View corrected invoice
          </button>
        )}
      </div>
      {completed && (
        <>
          <p role="status">
            {review.decision === "pending" ? (
              <>
                {review.resolution === "resolved" && "Exception resolved. "}
                {review.resolution === "awaiting_action" &&
                  (review.replaced_by
                    ? "Checking the corrected invoice. "
                    : `Awaiting action from ${review.recipient}. `)}
                Approval pending.
                {busy && " You can add notes while the investigation runs."}
              </>
            ) : (
              <>
                Decision recorded as {review.decision}. Only notes can be added.
              </>
            )}
          </p>
          <ReviewForm
            {...actions}
            review={review}
            validation={matching?.status}
            investigating={busy}
          />
        </>
      )}
    </section>
  );
}
