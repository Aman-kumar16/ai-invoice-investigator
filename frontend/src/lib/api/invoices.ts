import { request } from "./client";
import type { components } from "./api.generated";
export type Invoice = components["schemas"]["Invoice"];
export const listInvoices = () => request<Invoice[]>("/invoices");
export const selectSample = (id: string) =>
  request<Invoice>("/samples/" + encodeURIComponent(id), { method: "POST" });
export async function upload(file: File, replaces?: string) {
  if (!/\.(pdf|xml)$/i.test(file.name))
    throw new Error("Choose a PDF or XML file.");
  if (file.size === 0 || file.size > 5 * 1024 * 1024)
    throw new Error("Choose a non-empty invoice up to 5 MiB.");
  const body = new FormData();
  body.append("file", file);
  const query = replaces ? "?replaces=" + encodeURIComponent(replaces) : "";
  return request<Invoice>("/invoices" + query, { method: "POST", body });
}

export type ReviewRequest = components["schemas"]["ReviewRequest"];
export const reviewInvoice = (id: string, review: ReviewRequest) =>
  request<Invoice>("/invoices/" + encodeURIComponent(id) + "/review", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(review),
  });

export const investigate = (id: string) =>
  request<Invoice>("/invoices/" + encodeURIComponent(id) + "/investigate", {
    method: "POST",
  });
