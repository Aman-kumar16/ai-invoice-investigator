import { afterEach, expect, it, vi } from "vitest";
import { upload, listInvoices } from "./invoices";
afterEach(() => vi.unstubAllGlobals());
// Invalid uploads must be stopped before their contents leave the browser.
it.each([
  new File(["test"], "test.exe"),
  new File([], "empty.pdf"),
  new File([new Uint8Array(5242881)], "large.xml"),
])("rejects invalid files locally", async (file) => {
  const fetch = vi.fn();
  vi.stubGlobal("fetch", fetch);
  await expect(upload(file)).rejects.toThrow("Choose");
  expect(fetch).not.toHaveBeenCalled();
});

// Avoid exposing proxy response bodies and internal stack traces.
it("handles an HTML gateway failure", async () => {
  vi.stubGlobal(
    "fetch",
    vi
      .fn()
      .mockResolvedValue(
        new Response("<html>proxy failure</html>", { status: 502 }),
      ),
  );
  await expect(listInvoices()).rejects.toThrow("unavailable");
});
