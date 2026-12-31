import { FilePlus2, Inbox, RefreshCw, Search } from "lucide-react";
import { invoicePath, setParams, useLocation } from "../app/location";
import { api, jobActive, type RegisterEntry } from "../lib/api/v1";
import { amount } from "../lib/formatting/amount";
import {
  DateValue,
  Empty,
  ErrorNotice,
  Loading,
  PageHeader,
  Status,
  Table,
} from "../features/workbench/ui";
import { useResource } from "../features/workbench/useResource";

const hasActiveJobs = (entries: RegisterEntry[]) =>
  entries.some((row) => jobActive(row.processing_status));
const selection = (
  <a className="button primary" href="#/samples">
    <FilePlus2 aria-hidden="true" size={17} /> Select sample invoice
  </a>
);

export function Register() {
  const { path, params } = useLocation();
  const {
    data: entries,
    error,
    refresh,
  } = useResource(api.register, hasActiveJobs, true);
  const query = params.get("q") || "";
  const filter = params.get("status") || "";
  function filterBy(key: string, value: string) {
    if (value) params.set(key, value);
    else params.delete(key);
    setParams(path, params);
  }
  const rows = entries?.filter(
    (row) =>
      (!filter ||
        row.validation_status === filter ||
        row.approval_status === filter) &&
      [row.invoice_number, row.supplier_name]
        .join(" ")
        .toLowerCase()
        .includes(query.trim().toLowerCase()),
  );
  return (
    <>
      <PageHeader
        title="Invoice Register"
        description="Track validation, investigations, and decisions for this session."
        action={selection}
      />
      {!entries && (
        <p>
          The hosted demo can take about a minute to start after inactivity. If
          the register fails to load, wait briefly and select Try again.
        </p>
      )}
      {error && <ErrorNotice message={error} retry={refresh} />}
      {!entries && !error && <Loading>Loading invoice register…</Loading>}
      {entries && (
        <>
          <dl className="metrics">
            <div>
              <dt>Invoices</dt>
              <dd>{entries.length}</dd>
            </div>
            <div>
              <dt>Awaiting review</dt>
              <dd>
                {
                  entries.filter(
                    (row) =>
                      row.approval_status === "pending" &&
                      row.validation_status !== "pending",
                  ).length
                }
              </dd>
            </div>
            <div>
              <dt>Exceptions</dt>
              <dd>
                {
                  entries.filter((row) => row.validation_status === "exception")
                    .length
                }
              </dd>
            </div>
            <div>
              <dt>Approved</dt>
              <dd>
                {
                  entries.filter((row) => row.approval_status === "approved")
                    .length
                }
              </dd>
            </div>
          </dl>
          {!entries.length ? (
            <Empty title="No invoices in this session">
              <Inbox size={32} aria-hidden="true" />
              <p>Choose a sample PDF to start reviewing invoices.</p>
              {selection}
            </Empty>
          ) : (
            <section className="panel" aria-label="Submitted invoices">
              <div className="table-toolbar">
                <label className="search-field">
                  <Search size={16} aria-hidden="true" />
                  <span className="sr-only">Search invoices</span>
                  <input
                    type="search"
                    name="invoice-search"
                    autoComplete="off"
                    placeholder="Search invoice or supplier…"
                    value={query}
                    onChange={(event) => filterBy("q", event.target.value)}
                  />
                </label>
                <label className="inline-field">
                  Status{" "}
                  <select
                    name="invoice-status"
                    value={filter}
                    onChange={(event) => filterBy("status", event.target.value)}
                  >
                    <option value="">All statuses</option>
                    <option value="matched">Matched</option>
                    <option value="exception">Exception</option>
                    <option value="failed">Validation failed</option>
                    <option value="approved">Approved</option>
                    <option value="rejected">Rejected</option>
                  </select>
                </label>
                <button className="button secondary" onClick={() => refresh()}>
                  <RefreshCw size={15} aria-hidden="true" /> Refresh
                </button>
              </div>
              {rows?.length ? (
                <Table
                  title="Invoice register"
                  headers={[
                    "Invoice",
                    "Supplier",
                    "Gross amount",
                    "Validation",
                    "Decision",
                    "Submitted",
                  ]}
                >
                  {rows.map((row) => (
                    <tr key={row.id}>
                      <th scope="row">
                        <a
                          className="record-link"
                          href={`#${invoicePath(row.id)}`}
                        >
                          {row.invoice_number ?? "Open submitted invoice"}
                        </a>
                      </th>
                      <td>{row.supplier_name ?? "—"}</td>
                      <td className="number">
                        {amount(row.gross_amount, row.currency)}
                      </td>
                      <td>
                        <Status
                          value={
                            row.validation_status === "pending"
                              ? (row.processing_status ?? "pending")
                              : row.validation_status
                          }
                        />
                        {row.validation_status !== "pending" &&
                          jobActive(row.processing_status) && (
                            <small className="cell-note">
                              Investigation in progress
                            </small>
                          )}
                        {row.validation_status === "exception" &&
                          row.processing_status === "failed" && (
                            <small className="cell-note">
                              Investigation failed
                            </small>
                          )}
                      </td>
                      <td>
                        <Status value={row.approval_status} />
                      </td>
                      <td>
                        <DateValue value={row.created_at} />
                      </td>
                    </tr>
                  ))}
                </Table>
              ) : (
                <Empty title="No invoices match these filters" />
              )}
            </section>
          )}
        </>
      )}
    </>
  );
}
