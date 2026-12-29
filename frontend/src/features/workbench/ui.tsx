import type { ReactNode } from "react";
import { ArrowLeft, CircleAlert } from "lucide-react";

export function PageHeader({
  title,
  description,
  action,
}: {
  title: string;
  description?: string;
  action?: ReactNode;
}) {
  return (
    <div className="page-header">
      <div>
        <h1>{title}</h1>
        {description && <p>{description}</p>}
      </div>
      {action}
    </div>
  );
}

export function BackLink({
  href,
  children,
}: {
  href: string;
  children: ReactNode;
}) {
  return (
    <a className="back-link" href={href}>
      <ArrowLeft size={16} aria-hidden="true" />
      {children}
    </a>
  );
}

export function label(value: string) {
  const text = value.replaceAll("_", " ");
  return text.charAt(0).toUpperCase() + text.slice(1);
}

export function Badge({
  children,
  tone = "neutral",
}: {
  children: ReactNode;
  tone?: "neutral" | "green" | "amber" | "blue" | "red";
}) {
  return <span className={`status-badge ${tone}`}>{children}</span>;
}

export function Status({ value, text }: { value: string; text?: string }) {
  const tone = [
    "matched",
    "approved",
    "passed",
    "completed",
    "resolved",
  ].includes(value)
    ? "green"
    : ["exception", "escalated"].includes(value)
      ? "amber"
      : ["failed", "rejected"].includes(value)
        ? "red"
        : ["queued", "processing"].includes(value)
          ? "blue"
          : "neutral";
  return <Badge tone={tone}>{text ?? label(value)}</Badge>;
}

const dateOnly = new Intl.DateTimeFormat("en-GB", {
  dateStyle: "medium",
  timeZone: "UTC",
});
const dateTime = new Intl.DateTimeFormat("en-GB", {
  dateStyle: "medium",
  timeStyle: "short",
});

export function DateValue({ value }: { value?: string | null }) {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.valueOf())) return value;
  return (
    <time dateTime={value}>
      {(value.length === 10 ? dateOnly : dateTime).format(date)}
    </time>
  );
}

export function ErrorNotice({
  message,
  retry,
}: {
  message: string;
  retry?: () => void;
}) {
  return (
    <div className="notice error-notice" role="alert">
      <CircleAlert size={18} aria-hidden="true" />
      <span>{message}</span>
      {retry && (
        <button className="button secondary" onClick={() => retry()}>
          Try again
        </button>
      )}
    </div>
  );
}

export function Loading({ children }: { children: ReactNode }) {
  return (
    <p className="notice info-notice" role="status">
      {children}
    </p>
  );
}

export function Empty({
  title,
  children,
}: {
  title: string;
  children?: ReactNode;
}) {
  return (
    <div className="empty-panel">
      <h2>{title}</h2>
      {children}
    </div>
  );
}

export function Table({
  title,
  headers,
  children,
  limited = false,
}: {
  title: string;
  headers: string[];
  children: ReactNode;
  limited?: boolean;
}) {
  return (
    <>
      <p className="table-hint">Scroll to see more columns</p>
      <div
        className={limited ? "table-scroll limited-table" : "table-scroll"}
        tabIndex={0}
        role="region"
        aria-label={title}
        data-columns={headers.length}
      >
        <table>
          <caption className="sr-only">{title}</caption>
          <thead>
            <tr>
              {headers.map((header) => (
                <th scope="col" key={header}>
                  {header}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>{children}</tbody>
        </table>
      </div>
    </>
  );
}
