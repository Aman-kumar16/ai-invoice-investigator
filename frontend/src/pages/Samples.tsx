import { useCallback, useEffect, useRef, useState } from "react";
import { ChevronRight, FileText } from "lucide-react";
import { invoicePath, useLocation } from "../app/location";
import { PdfPreview } from "../features/workbench/PdfPreview";
import {
  BackLink,
  Empty,
  ErrorNotice,
  Loading,
  PageHeader,
} from "../features/workbench/ui";
import { useResource } from "../features/workbench/useResource";
import { api, type Sample } from "../lib/api/v1";

function SamplePreview({ sample }: { sample: Sample }) {
  const load = useCallback(
    (signal: AbortSignal) => api.samplePdf(sample.id, signal),
    [sample.id],
  );
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    if (window.matchMedia("(max-width: 600px)").matches)
      heading.current?.focus();
  }, []);
  async function submit() {
    const selection = window.location.hash;
    setSending(true);
    setError("");
    try {
      const { invoice_id } = await api.submit(sample.id);
      if (window.location.hash === selection)
        window.location.hash = invoicePath(invoice_id);
    } catch (failure) {
      setError(
        failure instanceof Error
          ? failure.message
          : "The sample could not be submitted.",
      );
      setSending(false);
    }
  }
  return (
    <section className="panel preview-panel" aria-label="Selected sample">
      <div className="panel-heading sample-preview-heading">
        <div>
          <h2 ref={heading} tabIndex={-1}>
            {sample.name}
          </h2>
          {sample.description !== sample.name && <p>{sample.description}</p>}
          <p className="file-name">{sample.file_name}</p>
        </div>
        <button
          className="button primary"
          disabled={sending}
          onClick={() => void submit()}
        >
          {sending ? "Submitting…" : "Submit sample invoice"}
        </button>
      </div>
      <div className="panel-body">
        {error && (
          <>
            <ErrorNotice message={error} />
            <p className="submission-error-help">
              <a href="#/invoices">Check the invoice register</a> before
              retrying.
            </p>
          </>
        )}
        <PdfPreview load={load} fileName={sample.file_name} />
      </div>
    </section>
  );
}

export function Samples() {
  const { params } = useLocation();
  const { data, error, refresh } = useResource(api.samples);
  const selectedId = params.get("sample");
  const selected = data?.find((sample) => sample.id === selectedId);
  return (
    <>
      <BackLink href="#/invoices">Invoice Register</BackLink>
      <PageHeader
        title="Sample Invoice Selection"
        description="Preview a sample PDF before submitting it for validation."
      />
      {error && <ErrorNotice message={error} retry={refresh} />}
      {!data && !error && <Loading>Loading sample catalogue…</Loading>}
      {data &&
        (data.length ? (
          <div className="sample-layout">
            <section className="panel">
              <div className="panel-heading">
                <h2>Sample catalogue</h2>
                <span>{data.length} PDFs</span>
              </div>
              <ul className="sample-list">
                {data.map((sample) => (
                  <li key={sample.id}>
                    <a
                      className="sample-link"
                      aria-current={
                        selected?.id === sample.id ? "true" : undefined
                      }
                      href={`#/samples?sample=${encodeURIComponent(sample.id)}`}
                    >
                      <FileText size={18} aria-hidden="true" />
                      <span>
                        <strong>{sample.name}</strong>
                        <small>{sample.file_name}</small>
                      </span>
                      <ChevronRight size={16} aria-hidden="true" />
                    </a>
                  </li>
                ))}
              </ul>
            </section>
            {selected ? (
              <SamplePreview key={selected.id} sample={selected} />
            ) : (
              <Empty
                title={
                  selectedId ? "Sample not found" : "Select a sample to preview"
                }
              />
            )}
          </div>
        ) : (
          <Empty title="No samples available" />
        ))}
    </>
  );
}
