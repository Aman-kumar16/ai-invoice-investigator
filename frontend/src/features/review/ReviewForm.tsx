import { useState, type FormEvent } from "react";
import type { Invoice, ReviewRequest } from "../../lib/api/invoices";
import type { ReviewActions } from "./ReviewPanel";

type Props = Omit<ReviewActions, "onOpen"> & {
  review: Invoice["review"];
  validation?: NonNullable<Invoice["matching"]>["status"];
  investigating: boolean;
};
type Action = ReviewRequest["action"] | "replace";
const labels: Record<Action, string> = {
  note: "Add note",
  approve: "Approve invoice",
  reject: "Reject invoice",
  escalate: "Escalate",
  replace: "Upload corrected invoice",
  revalidate: "Revalidate",
  apply_update: "Apply demo update and revalidate",
};

function availableActions({
  review,
  validation,
  investigating,
}: Props): Action[] {
  const actions: Action[] = ["note"];
  if (investigating || review.replaced_by || review.decision !== "pending")
    return actions;
  if (validation === "matched") actions.push("approve");
  if (validation === "hold" || validation === "review") {
    if (review.available_update && review.recipient === review.available_update)
      actions.push("apply_update");
    actions.push("escalate", "revalidate", "replace");
  }
  actions.push("reject");
  return actions;
}

export function ReviewForm(props: Props) {
  const { onReplace, onReview, submitting, disabled, error, review } = props;
  const [selected, setSelected] = useState<Action>("note");
  const [note, setNote] = useState("");
  const [saved, setSaved] = useState(false);
  const options = availableActions(props);
  const action = options.includes(selected) ? selected : "note";
  const required = ["note", "reject", "escalate"].includes(action);
  const update = review.available_update;
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    setSaved(false);
    const success =
      action === "replace"
        ? await onReplace(fields.get("correction") as File)
        : await onReview({
            action,
            ...(note.trim() && { note: note.trim() }),
            ...(action === "escalate" && {
              recipient: fields.get("recipient") as ReviewRequest["recipient"],
            }),
          });
    if (success) {
      setNote("");
      setSelected("note");
      setSaved(true);
    }
  }

  return (
    <form onSubmit={submit} onChange={() => setSaved(false)}>
      <fieldset disabled={disabled} className="grid gap-3 min-w-0">
        <label>
          Review action
          <select
            value={action}
            onChange={(event) => setSelected(event.target.value as Action)}
          >
            {options.map((value) => (
              <option key={value} value={value}>
                {labels[value]}
              </option>
            ))}
          </select>
        </label>
        {update && options.includes("escalate") && (
          <p>
            {options.includes("apply_update")
              ? "Choose the demo update to simulate an authorized response from " +
                update +
                "."
              : "Escalate to " + update + " to try a simulated update."}
          </p>
        )}
        {action === "escalate" && (
          <>
            <label>
              Responsible party
              <select required name="recipient" defaultValue="">
                <option disabled value="">
                  Select a recipient
                </option>
                <option value="procurement">Procurement</option>
                <option value="receiving">Receiving</option>
                <option value="supplier">Supplier</option>
                <option value="approver">Approver</option>
              </select>
            </label>
            <p>Records the escalation in this session. No message is sent.</p>
          </>
        )}
        {(action === "approve" || action === "reject") && (
          <p className="warnings">
            This demo decision is final. No payment or message will be sent.
          </p>
        )}
        {action === "replace" ? (
          <>
            <label>
              Corrected file
              <input
                type="file"
                name="correction"
                required
                accept=".xml,.pdf"
              />
            </label>
            <p>
              Use a synthetic PDF or XML file up to 5 MiB. Text PDF content goes
              to Gemini. Both records stay in the session.
            </p>
          </>
        ) : (
          <label>
            {action === "note"
              ? "Note"
              : required
                ? "Reason"
                : "Note (optional)"}
            <textarea
              rows={2}
              maxLength={1000}
              required={required}
              value={note}
              onChange={(event) => setNote(event.target.value)}
            />
          </label>
        )}
        <button
          className="primary justify-self-start"
          disabled={required && !note.trim()}
          type="submit"
        >
          {submitting ? "Saving…" : labels[action]}
        </button>
      </fieldset>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {saved && <p role="status">Saved to audit history.</p>}
    </form>
  );
}
