import { useEffect, useState } from "react";
import {
  investigate,
  listInvoices,
  type Invoice,
} from "../../lib/api/invoices";

const POLL_MS = { processing: 1500, idle: 60000, retry: 10000 };

function isPending(invoice: Invoice) {
  const pending = (status?: string) =>
    status === "queued" || status === "processing";
  return pending(invoice.status) || pending(invoice.investigation?.status);
}

function message(error: unknown) {
  return error instanceof Error
    ? error.message
    : "Could not process your request.";
}

export function useInvoiceRegister() {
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
      let delay = POLL_MS.retry;
      try {
        const list = await listInvoices();
        if (!active) return;
        setInvoices(list);
        setOffline("");
        delay = list.some(isPending) ? POLL_MS.processing : POLL_MS.idle;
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

  return {
    invoices,
    selected,
    error,
    offline,
    submittingUpload: sending === "upload",
    busy: !!sending,
    submitUpload: (action: () => Promise<Invoice>) => submit(action),
    refreshList: () => setRefresh((r) => r + 1),
    openInvoice: (id: string) => setOpen(id),
    closeInvoice: () => setOpen(undefined),
    investigation: selected
      ? {
          onStart: () => submit(() => investigate(selected.id), selected.id),
          submitting: sending === selected.id,
          disabled: !!sending || !!offline,
          error:
            offline ||
            (requestError?.id === selected.id ? requestError.message : ""),
        }
      : undefined,
  };
}
