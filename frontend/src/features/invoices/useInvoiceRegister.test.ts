import { act, cleanup, renderHook } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { listInvoices, type Invoice } from "../../lib/api/invoices";
import { useInvoiceRegister } from "./useInvoiceRegister";
import { pendingReview } from "../../../tests/fixtures/review";

vi.mock("../../lib/api/invoices", () => ({ listInvoices: vi.fn() }));

const list = vi.mocked(listInvoices);
const invoice: Invoice = {
  id: "abc",
  created_at: "2026-12-24T11:00:00Z",
  filename: "demo.xml",
  status: "completed",
  error: null,
  supplier_id: null,
  warnings: [],
  matching: null,
  investigation: null,
  data: null,
  review: pendingReview,
};

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.resetAllMocks();
});

// A stale poll must not replace the response from a newer manual refresh.
it("ignores an older pending request after a refresh", async () => {
  let resolveOld!: (value: Invoice[]) => void;
  list
    .mockReturnValueOnce(
      new Promise((resolve) => {
        resolveOld = resolve;
      }),
    )
    .mockResolvedValueOnce([invoice]);
  const { result } = renderHook(useInvoiceRegister);
  await act(async () => result.current.refreshList());
  expect(result.current.invoices).toEqual([invoice]);
  await act(async () => resolveOld([]));
  expect(result.current.invoices).toEqual([invoice]);
});

// Recovery resumes rapid polling during investigations, then backs off on completion.
it("recovers after a network error and slows down after the investigation", async () => {
  vi.useFakeTimers();
  list
    .mockRejectedValueOnce(new Error("offline"))
    .mockResolvedValueOnce([
      {
        ...invoice,
        investigation: { status: "processing", result: null, error: null },
      },
    ])
    .mockResolvedValue([invoice]);
  const { result, unmount } = renderHook(useInvoiceRegister);
  const tick = async (ms: number) =>
    act(async () => {
      await vi.advanceTimersByTimeAsync(ms);
    });
  await tick(0);
  expect(result.current.offline).toBe("offline");
  await tick(10000);
  expect(result.current.offline).toBe("");
  expect(result.current.invoices?.[0].investigation?.status).toBe("processing");
  await tick(1500);
  expect(list).toHaveBeenCalledTimes(3);
  await tick(59999);
  expect(list).toHaveBeenCalledTimes(3);
  await tick(1);
  expect(list).toHaveBeenCalledTimes(4);
  unmount();
  await tick(60000);
  expect(list).toHaveBeenCalledTimes(4);
});
