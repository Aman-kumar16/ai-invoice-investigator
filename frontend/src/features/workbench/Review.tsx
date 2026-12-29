import { useEffect, useRef, useState, type FormEvent } from "react";
import { ApiError } from "../../lib/api/client";
import {
  api,
  type AuditEvent,
  type Decision,
  type InvoiceDetail,
} from "../../lib/api/v1";
import { Dialog } from "./Dialog";
import { DateValue, ErrorNotice, label, Status } from "./ui";

const actionLabels = {
  approve: {
    name: "Approve invoice",
    confirmation: "Confirm approval",
    tone: "primary",
  },
  reject: {
    name: "Reject invoice",
    confirmation: "Confirm rejection",
    tone: "danger",
  },
  escalate: {
    name: "Escalate",
    confirmation: "Record escalation",
    tone: "secondary",
  },
};

const eventLabels: Record<string, string> = {
  submitted: "Invoice submitted",
  processing_started: "Processing started",
  processing_failed: "Processing failed",
  processing_retried: "Processing retried",
  validation_completed: "Validation completed",
  investigation_requested: "Investigation requested",
  investigation_completed: "Investigation completed",
  decision_escalated: "Escalation recorded",
  decision_approved: "Invoice approved",
  decision_rejected: "Invoice rejected",
};

export function Review({
  invoice,
  busy,
  onUpdated,
  onConflict,
}: {
  invoice: InvoiceDetail;
  busy: boolean;
  onUpdated: () => void;
  onConflict: () => void;
}) {
  const [action, setAction] = useState<Decision["action"]>();
  const decisions = invoice.audit_events.filter((event) =>
    event.event_type.startsWith("decision_"),
  );
  const latest = decisions[decisions.length - 1];
  const pending = invoice.approval_status === "pending";
  const escalated = pending && latest?.event_type === "decision_escalated";
  const block = invoice.review.approval_block_reason;
  return (
    <section className="panel" aria-labelledby="review-heading">
      <div className="panel-heading">
        <h2 id="review-heading">Human Review</h2>
        <Status value={escalated ? "escalated" : invoice.approval_status} />
      </div>
      <div className="panel-body review-body">
        {pending ? (
          <>
            {escalated && (
              <p>Escalation recorded. This invoice is still pending.</p>
            )}
            <p>
              {block ??
                (invoice.review.approval_reason_required
                  ? "Approval requires a justification."
                  : "Eligible for approval.")}
            </p>
            <div className="actions">
              <button
                className="button primary"
                disabled={busy || block !== null}
                onClick={() => setAction("approve")}
              >
                Approve invoice
              </button>
              <button
                className="button danger"
                disabled={busy}
                onClick={() => setAction("reject")}
              >
                Reject invoice
              </button>
              <button
                className="button secondary"
                disabled={busy}
                onClick={() => setAction("escalate")}
              >
                Escalate
              </button>
            </div>
          </>
        ) : (
          <>
            <strong>Final decision recorded</strong>
            {latest && (
              <p>
                <DateValue value={latest.created_at} />
              </p>
            )}
          </>
        )}
        {typeof latest?.details.reason === "string" &&
          latest.details.reason && (
            <div className="decision-reason">
              <strong>
                {escalated ? "Escalation reason" : "Decision reason"}
              </strong>
              <DecisionReason reason={latest.details.reason} />
            </div>
          )}
      </div>
      {pending && action && (
        <DecisionDialog
          invoice={invoice}
          action={action}
          onClose={() => setAction(undefined)}
          onUpdated={onUpdated}
          onConflict={onConflict}
        />
      )}
    </section>
  );
}

function DecisionDialog({
  invoice,
  action,
  onClose,
  onUpdated,
  onConflict,
}: {
  invoice: InvoiceDetail;
  action: Decision["action"];
  onClose: () => void;
  onUpdated: () => void;
  onConflict: () => void;
}) {
  const [reason, setReason] = useState("");
  const [error, setError] = useState("");
  const [sending, setSending] = useState(false);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const required =
    action !== "approve" || invoice.review.approval_reason_required;
  const blocked = action === "approve" && invoice.review.approval_block_reason;
  const dirty = Boolean(reason.trim());
  const text = actionLabels[action];
  useEffect(() => {
    if (!dirty) return;
    function beforeUnload(event: BeforeUnloadEvent) {
      event.preventDefault();
    }
    window.addEventListener("beforeunload", beforeUnload);
    return () => window.removeEventListener("beforeunload", beforeUnload);
  }, [dirty]);
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (required && !reason.trim()) {
      setError("Enter a reason for this decision.");
      inputRef.current?.focus();
      return;
    }
    setError("");
    setSending(true);
    try {
      await api.decide(invoice.id, { action, reason: reason.trim() || null });
      onClose();
      onUpdated();
    } catch (failure) {
      setError(
        failure instanceof Error
          ? failure.message
          : "The decision could not be recorded.",
      );
      if (
        failure instanceof ApiError &&
        [401, 403, 404, 409].includes(failure.status)
      )
        onConflict();
      setSending(false);
    }
  }
  return (
    <Dialog title={text.name} onClose={onClose} busy={sending}>
      <form
        className="decision-form"
        onSubmit={(event) => void submit(event)}
        noValidate
      >
        <p>
          {action === "escalate"
            ? "This records the escalation and leaves the invoice pending."
            : "This decision is final."}
        </p>
        <label htmlFor="decision-justification">
          {required ? "Justification" : "Justification (optional)"}
        </label>
        <textarea
          id="decision-justification"
          name="justification"
          autoComplete="off"
          rows={4}
          maxLength={4000}
          required={required}
          ref={inputRef}
          value={reason}
          onChange={(event) => setReason(event.target.value)}
          aria-invalid={
            error === "Enter a reason for this decision." || undefined
          }
          aria-describedby={error ? "decision-error" : undefined}
        />
        {error && (
          <div id="decision-error">
            <ErrorNotice message={error} />
          </div>
        )}
        {blocked && !error && <ErrorNotice message={blocked} />}
        <div className="actions">
          <button
            className={`button ${text.tone}`}
            disabled={sending || Boolean(blocked)}
            type="submit"
          >
            {sending ? "Recording decision…" : text.confirmation}
          </button>
          <button
            className="button secondary"
            disabled={sending}
            type="button"
            onClick={onClose}
          >
            Cancel
          </button>
        </div>
      </form>
    </Dialog>
  );
}

export function AuditHistory({ events }: { events: AuditEvent[] }) {
  const [expanded, setExpanded] = useState(false);
  const limited = events.length > 5 && !expanded;
  return (
    <section className="panel" aria-labelledby="audit-heading">
      <div className="panel-heading">
        <h2 id="audit-heading">Audit history</h2>
        {events.length > 5 && (
          <button
            className="button secondary"
            aria-expanded={expanded}
            onClick={() => setExpanded(!expanded)}
          >
            {expanded ? "Collapse history" : "Expand history"}
          </button>
        )}
      </div>
      <div
        className={limited ? "panel-body limited-audit" : "panel-body"}
        tabIndex={limited ? 0 : undefined}
        aria-label={limited ? "Scrollable audit entries" : undefined}
        role={limited ? "region" : undefined}
      >
        {events.length ? (
          <ol className="audit-list">
            {events
              .slice()
              .reverse()
              .map((event) => (
                <li key={event.id}>
                  <strong>
                    {eventLabels[event.event_type] ?? label(event.event_type)}
                  </strong>
                  <small>
                    <DateValue value={event.created_at} />
                  </small>
                  {typeof event.details.reason === "string" && (
                    <DecisionReason reason={event.details.reason} />
                  )}
                  {typeof event.details.status === "string" && (
                    <Status value={event.details.status} />
                  )}
                  {typeof event.details.job_type === "string" && (
                    <p>{label(event.details.job_type)}</p>
                  )}
                </li>
              ))}
          </ol>
        ) : (
          <p>No events recorded.</p>
        )}
      </div>
    </section>
  );
}

function DecisionReason({ reason }: { reason: string }) {
  const [expanded, setExpanded] = useState(false);
  const long = reason.length > 180;
  return (
    <>
      <p className="decision-reason">
        {long && !expanded ? reason.slice(0, 180).trimEnd() + "…" : reason}
      </p>
      {long && (
        <button
          className="button secondary"
          aria-expanded={expanded}
          onClick={() => setExpanded(!expanded)}
        >
          {expanded ? "Show less" : "Show full reason"}
        </button>
      )}
    </>
  );
}
