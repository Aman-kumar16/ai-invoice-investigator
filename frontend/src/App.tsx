import { useEffect, useState } from "react";
import {
  ScanLine,
  ShieldCheck,
  ChevronRight,
  Files,
  LoaderCircle,
  RotateCw,
} from "lucide-react";
import { Intake } from "./Intake";
import { Details, Status, amount } from "./Details";
import { investigate, listInvoices, type Invoice } from "./api";

function message(error: unknown) {
  return error instanceof Error
    ? error.message
    : "Could not process your request.";
}

export default function App() {
  const [invoices, setInvoices] = useState<Invoice[] | null>(null);
  const [open, setOpen] = useState<string>();
  const [error, setError] = useState("");
  const [offline, setOffline] = useState("");
  const [sending, setSending] = useState<string>();
  const [requestError, setRequestError] = useState<{
    id: string;
    message: string;
  }>();
  const [refresh, setRefresh] = useState(0);
  const selected = invoices?.find((i) => i.id === open);
  useEffect(() => {
    if (sending) return;
    let active = true;
    let timer: number;
    async function sync() {
      let delay = 10000;
      try {
        const list = await listInvoices();
        if (!active) return;
        setInvoices(list);
        setOffline("");
        delay = list.some(
          (i) =>
            ["queued", "processing"].includes(i.status) ||
            ["queued", "processing"].includes(i.investigation?.status ?? ""),
        )
          ? 1500
          : 60000;
      } catch (e) {
        if (active) setOffline(message(e));
      }
      if (active) timer = window.setTimeout(sync, delay);
    }
    void sync();
    return () => {
      active = false;
      window.clearTimeout(timer);
    };
  }, [sending, refresh]);
  async function submit(
    action: () => Promise<Invoice>,
    investigationId?: string,
  ) {
    if (sending || !invoices) return;
    setSending(investigationId ?? "upload");
    setRequestError(undefined);
    setError("");
    try {
      const result = await action();
      setInvoices((current) => [
        result,
        ...(current ?? []).filter((i) => i.id !== result.id),
      ]);
      if (!investigationId) setOpen(result.id);
    } catch (e) {
      if (investigationId)
        setRequestError({ id: investigationId, message: message(e) });
      else setError(message(e));
    } finally {
      setSending(undefined);
    }
  }

  return (
    <>
      <header>
        <div className="wrap flex items-center justify-between gap-2">
          <div className="logo flex items-center gap-2">
            <span>
              <ScanLine size={23} />
            </span>
            Invoice Investigator
          </div>
          <div className="session flex items-center gap-2">
            <ShieldCheck size={16} />
            Private session
          </div>
        </div>
      </header>
      <main className="wrap">
        <h1>Invoice register</h1>
        <p className="subtitle">
          Check invoices against purchase orders and goods receipts.
        </p>
        {offline && (
          <div
            role="alert"
            className="error flex gap-2 justify-between flex-wrap"
          >
            {offline}
            <button
              className="inline-flex gap-1 items-center"
              onClick={() => setRefresh((r) => r + 1)}
            >
              <RotateCw size={15} />
              Retry
            </button>
          </div>
        )}
        <Intake
          disabled={!invoices || !!sending || !!offline}
          onSubmit={submit}
        />
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
        {sending === "upload" && (
          <p className="flex items-center gap-2 my-3" role="status">
            <LoaderCircle size={16} className="motion-safe:animate-spin" />
            Submitting invoice…
          </p>
        )}
        <section className="register">
          <div className="flex justify-between items-center mb-4">
            <h2 className="flex gap-2 items-center">
              Session invoices{" "}
              <span className="count">{invoices?.length ?? 0}</span>
            </h2>
            <button
              className="icon"
              aria-label="Refresh invoices"
              disabled={!!sending}
              onClick={() => setRefresh((r) => r + 1)}
            >
              <RotateCw size={17} />
            </button>
          </div>
          {!invoices && !offline && <p role="status">Loading invoices…</p>}
          {invoices?.length === 0 && (
            <div className="empty flex items-center justify-center gap-3">
              <Files size={24} />
              <p>Your uploaded and sample invoices will appear here.</p>
            </div>
          )}
          {!!invoices?.length && (
            <div className="table-box">
              <div className="row labels" aria-hidden="true">
                <span>Invoice</span>
                <span>Supplier</span>
                <span>Total</span>
                <span>Status</span>
              </div>
              {invoices.map((item) => (
                <button
                  key={item.id}
                  className="row"
                  onClick={() => setOpen(item.id)}
                >
                  <div>
                    <strong>
                      {item.data?.invoice_number || item.filename}
                    </strong>
                    <small>
                      {new Date(item.created_at).toLocaleString("en-GB", {
                        dateStyle: "medium",
                        timeStyle: "short",
                      })}
                    </small>
                  </div>
                  <span>{item.data?.supplier_name || "—"}</span>
                  <span>
                    {amount(item.data?.gross_total, item.data?.currency)}
                  </span>
                  <Status invoice={item} />
                  <ChevronRight size={17} />
                </button>
              ))}
            </div>
          )}
        </section>
        {selected && (
          <Details
            invoice={selected}
            investigation={{
              onStart: () =>
                submit(() => investigate(selected.id), selected.id),
              submitting: sending === selected.id,
              disabled: !!sending || !!offline,
              error:
                offline ||
                (requestError?.id === selected.id ? requestError.message : ""),
            }}
            close={() => setOpen(undefined)}
          />
        )}
      </main>
    </>
  );
}
