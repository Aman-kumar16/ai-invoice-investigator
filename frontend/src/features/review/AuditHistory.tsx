import type { Invoice } from "../../lib/api/invoices";

function label(value: string) {
  const text = value.replaceAll("_", " ");
  return text.charAt(0).toUpperCase() + text.slice(1);
}

export function AuditHistory({
  history,
}: {
  history: Invoice["review"]["history"];
}) {
  return (
    <details className="audit">
      <summary>Audit history ({history.length})</summary>
      {history.length === 0 && <p>No events recorded in this session.</p>}
      <ol>
        {history.map(({ action, actor, at, note, details }, index) => (
          <li key={index} className="border-t border-slate-200 py-3">
            <strong>{label(action)}</strong>
            <p>
              {label(actor)} ·{" "}
              <time dateTime={at}>{new Date(at).toLocaleString("en-GB")}</time>
            </p>
            {note && <p className="whitespace-pre-wrap">{note}</p>}
            {Object.keys(details).length > 0 && (
              <details>
                <summary>Event details</summary>
                <dl>
                  {Object.entries(details).map(([key, value]) => (
                    <div key={key} className="mt-1">
                      <dt>{label(key)}</dt>
                      <dd className="whitespace-pre-wrap">
                        {typeof value === "string"
                          ? value
                          : JSON.stringify(value, null, 2)}
                      </dd>
                    </div>
                  ))}
                </dl>
              </details>
            )}
          </li>
        ))}
      </ol>
    </details>
  );
}
