import { useEffect, useState } from "react";
import { Download, ExternalLink } from "lucide-react";
import { ErrorNotice, Loading } from "./ui";

export function PdfPreview({
  fileName,
  load,
}: {
  fileName: string;
  load: (signal: AbortSignal) => Promise<Blob>;
}) {
  const [revision, setRevision] = useState(0);
  const [result, setResult] = useState<{ url?: string; error?: string }>({});
  useEffect(() => {
    const controller = new AbortController();
    let url: string | undefined;
    load(controller.signal)
      .then((blob) => {
        if (controller.signal.aborted) return;
        url = URL.createObjectURL(blob);
        setResult({ url });
      })
      .catch((error: unknown) => {
        if (!controller.signal.aborted)
          setResult({
            error:
              error instanceof Error
                ? error.message
                : "The PDF could not be opened.",
          });
      });
    return () => {
      controller.abort();
      if (url) URL.revokeObjectURL(url);
    };
  }, [load, revision]);

  if (result.error)
    return (
      <ErrorNotice
        message={result.error}
        retry={() => {
          setResult({});
          setRevision((value) => value + 1);
        }}
      />
    );
  if (!result.url) return <Loading>Loading PDF preview…</Loading>;
  return (
    <>
      <div className="pdf-actions">
        <a
          className="button secondary"
          href={result.url}
          target="_blank"
          rel="noreferrer"
        >
          <ExternalLink aria-hidden="true" size={16} /> Open PDF
        </a>
        <a className="button secondary" href={result.url} download={fileName}>
          <Download aria-hidden="true" size={16} /> Download PDF
        </a>
      </div>
      <iframe
        className="pdf-frame"
        title={`PDF preview of ${fileName}`}
        src={result.url + "#navpanes=0&view=Fit"}
      />
    </>
  );
}
