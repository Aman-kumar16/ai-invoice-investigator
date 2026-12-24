import { useEffect, useState } from "react";
import {
  investigate,
  listInvoices,
  reviewInvoice,
  upload,
  type ReviewRequest,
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
  const [sending, setSending] = useState<
    "upload" | "investigation" | "review"
  >();
  const [requestError, setRequestError] = useState<{
    id: string;
    kind: "investigation" | "review";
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
    kind: "upload" | "investigation" | "review",
  ) {
    if (sending || !invoices) return false;
    setSending(kind);
    setRequestError(undefined);
    setError("");
    try {
      const result = await action();
      setInvoices((current) => [
        result,
        ...(current ?? []).filter((i) => i.id !== result.id),
      ]);
      if (kind === "upload") setOpen(result.id);
      else if (result.id !== open)
        setOpen((current) => (current === open ? result.id : current));
      return true;
    } catch (e) {
      if (kind !== "upload" && open)
        setRequestError({ id: open, kind, message: message(e) });
      else setError(message(e));
      return false;
    } finally {
      setSending(undefined);
    }
  }

  function controls(kind: "review" | "investigation") {
    return {
      submitting: sending === kind,
      disabled: !!sending || !!offline,
      error:
        requestError?.id === open && requestError?.kind === kind
          ? requestError.message
          : "",
    };
  }

  return {
    invoices,
    selected,
    error,
    offline,
    submittingUpload: sending === "upload",
    busy: !!sending,
    submitUpload: async (action: () => Promise<Invoice>) => {
      await submit(action, "upload");
    },
    refreshList: () => setRefresh((r) => r + 1),
    openInvoice: (id: string) => setOpen(id),
    closeInvoice: () => setOpen(undefined),
    investigation: selected
      ? {
          ...controls("investigation"),
          onStart: () =>
            submit(() => investigate(selected.id), "investigation"),
        }
      : undefined,
    review: selected
      ? {
          ...controls("review"),
          onReview: (request: ReviewRequest) =>
            submit(() => reviewInvoice(selected.id, request), "review"),
          onReplace: (file: File) =>
            submit(() => upload(file, selected.id), "review"),
          onOpen: setOpen,
        }
      : undefined,
  };
}
