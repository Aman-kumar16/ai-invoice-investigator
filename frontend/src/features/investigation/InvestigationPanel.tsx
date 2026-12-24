import { LoaderCircle, Search } from "lucide-react";
import type { Invoice } from "../../lib/api/invoices";

export type InvestigationActions = {
  onStart: () => void;
  submitting: boolean;
  disabled: boolean;
  error: string;
};

export function InvestigationPanel({
  job,
  onStart,
  submitting,
  disabled,
  error,
  historical,
  mode,
}: InvestigationActions & {
  job: Invoice["investigation"];
  historical?: boolean;
  mode?: NonNullable<Invoice["matching"]>["investigation_mode"];
}) {
  const result = job?.result;
  const pending =
    submitting || job?.status === "queued" || job?.status === "processing";
  return (
    <section className="investigation" aria-labelledby="investigation-heading">
      <h3 id="investigation-heading" className="flex items-center gap-2">
        <Search size={17} aria-hidden />
        {historical ? "Previous investigation" : "Investigation"}
      </h3>
      {!job && !submitting && (
        <>
          <p id="investigation-notice">
            {mode === "local"
              ? "This check uses local records only."
              : "Investigating sends matched invoice details and retrieved evidence to Gemini."}{" "}
            The invoice stays on hold.
          </p>
          <button
            className="primary"
            aria-describedby="investigation-notice"
            onClick={onStart}
            disabled={disabled}
          >
            Investigate
          </button>
        </>
      )}
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {pending && (
        <p role="status" className="flex items-center gap-2">
          <LoaderCircle
            size={16}
            className="motion-safe:animate-spin"
            aria-hidden
          />
          {submitting
            ? "Requesting investigation..."
            : job?.status === "queued"
              ? "Investigation queued"
              : "Reviewing evidence..."}
        </p>
      )}
      {job?.status === "failed" && (
        <p role="alert" className="error">
          {job.error || "Investigation failed."}{" "}
          {!historical && "The invoice remains on hold."}
        </p>
      )}
      {job?.status === "completed" && result && (
        <>
          <p role="status" className={result.uncertain ? "warnings" : ""}>
            {historical
              ? "These findings describe the original hold."
              : result.uncertain
                ? "Evidence is inconclusive. Human review required."
                : "Review the evidence before acting. The invoice remains on hold."}
          </p>
          <h4>Possible cause</h4>
          <p>{result.cause}</p>
          <h4>Suggested next step</h4>
          <p>{result.recommendation}</p>
          {result.gaps.length > 0 && (
            <>
              <h4>Missing or conflicting evidence</h4>
              <ul className="list-disc pl-5">
                {result.gaps.map((gap, index) => (
                  <li key={index}>{gap}</li>
                ))}
              </ul>
            </>
          )}
          <h4>Sources ({result.citations.length})</h4>
          {result.citations.length === 0 && <p>No sources cited.</p>}
          {result.citations.map((citation) => (
            <details key={citation.id}>
              <summary>
                <strong>{citation.id}</strong> {citation.title}
              </summary>
              <p className="whitespace-pre-wrap">{citation.text}</p>
            </details>
          ))}
        </>
      )}
    </section>
  );
}
