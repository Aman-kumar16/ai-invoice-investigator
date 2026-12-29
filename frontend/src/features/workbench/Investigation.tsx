import { useState } from "react";
import { FileSearch } from "lucide-react";
import { invoicePath, orderPath } from "../../app/location";
import type { Evidence, InvoiceDetail } from "../../lib/api/v1";
import { Dialog } from "./Dialog";
import { DateValue, Status } from "./ui";
import { checkName, comparison } from "./Validation";

export function Investigation({
  invoice,
  busy,
  onInvestigate,
}: {
  invoice: InvoiceDetail;
  busy: boolean;
  onInvestigate: () => void;
}) {
  const [selected, setSelected] = useState<Evidence>();
  const result = invoice.investigation;
  const discrepancies =
    invoice.validation_results?.filter((check) => check.status === "failed") ??
    [];
  const cited = new Set(
    result?.findings.flatMap((finding) => finding.evidence_refs),
  );
  const otherEvidence =
    result?.evidence.filter((evidence) => !cited.has(evidence.ref)) ?? [];
  const sourceUrl = selected?.ref.startsWith("po:")
    ? orderPath(selected.ref.slice(3))
    : selected?.ref.startsWith("invoice:")
      ? invoicePath(selected.ref.slice(8))
      : null;
  return (
    <section className="panel" aria-labelledby="investigation-heading">
      <div className="panel-heading">
        <h2 id="investigation-heading">AI Investigation</h2>
        {result && <Status value={result.status} />}
      </div>
      <div className="panel-body investigation-content">
        {!result &&
          (invoice.review.can_investigate ? (
            <div className="stack">
              <p>
                Investigate the discrepancies using available procurement
                records, invoice history, and supplier correspondence.
              </p>
              <div>
                <button
                  className="button primary"
                  disabled={busy}
                  onClick={onInvestigate}
                >
                  <FileSearch size={16} aria-hidden="true" />
                  {busy ? "Starting investigation…" : "Investigate with AI"}
                </button>
              </div>
            </div>
          ) : (
            <p>
              {invoice.validation_status === "exception"
                ? "Investigation is unavailable for this invoice."
                : "Investigation is available for eligible validation exceptions."}
            </p>
          ))}
        {result?.status === "pending" && (
          <p>
            Findings and cited evidence will appear here when the investigation
            completes.
          </p>
        )}
        {result?.status === "failed" && (
          <p>Retry the investigation to request findings and evidence.</p>
        )}
        {!!result?.findings.length && (
          <div className="findings">
            {result.findings.map((finding) => {
              const recommendation = result.recommendations.find(
                (item) => item.discrepancy_id === finding.discrepancy_id,
              );
              const discrepancy = discrepancies[finding.discrepancy_id - 1];
              const values =
                discrepancy?.check === finding.check &&
                (discrepancy.expected != null || discrepancy.actual != null)
                  ? comparison(discrepancy, invoice)
                  : undefined;
              return (
                <article className="finding" key={finding.discrepancy_id}>
                  <h3>{checkName(finding.check)}</h3>
                  <p>{values ? discrepancy.message : finding.explanation}</p>
                  {values && (
                    <dl className="fact-grid">
                      <div>
                        <dt>Expected</dt>
                        <dd>{values.expected}</dd>
                      </div>
                      <div>
                        <dt>Actual</dt>
                        <dd>{values.actual}</dd>
                      </div>
                    </dl>
                  )}
                  {finding.interpretation &&
                    finding.interpretation !== finding.explanation && (
                      <p>{finding.interpretation}</p>
                    )}
                  {!!finding.evidence_refs.length && (
                    <div className="source-list">
                      <h4>Sources</h4>
                      <div className="evidence-links">
                        {finding.evidence_refs.map((reference) => {
                          const evidence = result.evidence.find(
                            (item) => item.ref === reference,
                          );
                          return evidence ? (
                            <button
                              className="button secondary"
                              key={reference}
                              onClick={() => setSelected(evidence)}
                            >
                              {reference}
                            </button>
                          ) : (
                            <span key={reference}>
                              {reference} (excerpt unavailable)
                            </span>
                          );
                        })}
                      </div>
                    </div>
                  )}
                  {recommendation?.action && (
                    <div className="recommendation">
                      <h4>Recommended next step</h4>
                      <p>
                        <strong>{recommendation.action}</strong>
                      </p>
                      {recommendation.reasoning && (
                        <p>{recommendation.reasoning}</p>
                      )}
                    </div>
                  )}
                  <FindingNotes
                    title="Limitations"
                    notes={finding.limitations}
                  />
                  <FindingNotes
                    title="Contradictions"
                    notes={finding.contradictions}
                  />
                  <FindingNotes
                    title="Unresolved questions"
                    notes={finding.unresolved_questions}
                  />
                </article>
              );
            })}
          </div>
        )}
        {result &&
          (result.status === "completed" || result.status === "resolved") &&
          !result.findings.length && <p>No findings were recorded.</p>}
        {!!otherEvidence.length && (
          <details className="retrieved-evidence">
            <summary>Other sources ({otherEvidence.length})</summary>
            <div className="evidence-links">
              {otherEvidence.map((evidence) => (
                <button
                  className="button secondary"
                  key={evidence.ref}
                  onClick={() => setSelected(evidence)}
                >
                  {evidence.ref}
                </button>
              ))}
            </div>
          </details>
        )}
        {result?.resolved_at && (
          <p className="resolution-note">
            Resolved <DateValue value={result.resolved_at} />
            {result.resolution_notes && (
              <span> · {result.resolution_notes}</span>
            )}
          </p>
        )}
      </div>
      {selected && (
        <Dialog title="Evidence excerpt" onClose={() => setSelected(undefined)}>
          <p className="file-name">{selected.ref}</p>
          <blockquote>{selected.excerpt}</blockquote>
          {sourceUrl && (
            <a className="button secondary" href={`#${sourceUrl}`}>
              Open source record
            </a>
          )}
        </Dialog>
      )}
    </section>
  );
}

function FindingNotes({ title, notes }: { title: string; notes: string[] }) {
  return notes.length ? (
    <div className="finding-notes">
      <h4>{title}</h4>
      <ul>
        {notes.map((note, index) => (
          <li key={index}>{note}</li>
        ))}
      </ul>
    </div>
  ) : null;
}
