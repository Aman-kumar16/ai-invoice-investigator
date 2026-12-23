import type { components } from "./api.generated";
export type Invoice = components["schemas"]["Invoice"];
const root = "/api/v1";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(root + path, {
      cache: "no-store",
      ...init,
      signal: AbortSignal.timeout(30000),
    });
  } catch {
    throw new Error(
      "Cannot reach the invoice service. Check your connection and try again.",
    );
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new Error(
      typeof body?.detail === "string"
        ? body.detail
        : "The invoice service is unavailable. Try again shortly.",
    );
  }
  if (!response.headers.get("content-type")?.includes("application/json"))
    throw new Error("The invoice service did not return invoice data.");
  return response.json();
}
export const listInvoices = () => request<Invoice[]>("/invoices");
export const selectSample = (id: string) =>
  request<Invoice>("/samples/" + encodeURIComponent(id), { method: "POST" });
export async function upload(file: File) {
  if (!/\.(pdf|xml)$/i.test(file.name))
    throw new Error("Choose a PDF or XML file.");
  if (file.size === 0 || file.size > 5 * 1024 * 1024)
    throw new Error("Choose a non-empty invoice up to 5 MiB.");
  const body = new FormData();
  body.append("file", file);
  return request<Invoice>("/invoices", { method: "POST", body });
}

export const investigate = (id: string) =>
  request<Invoice>("/invoices/" + encodeURIComponent(id) + "/investigate", {
    method: "POST",
  });
