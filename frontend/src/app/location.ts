import { useSyncExternalStore } from "react";

function subscribe(notify: () => void) {
  window.addEventListener("hashchange", notify);
  return () => window.removeEventListener("hashchange", notify);
}

export function useLocation() {
  const hash = useSyncExternalStore(subscribe, () => window.location.hash);
  const [path, query] = (hash.slice(1) || "/invoices").split("?");
  return { path, params: new URLSearchParams(query) };
}

export function setParams(path: string, params: URLSearchParams) {
  const query = params.toString();
  history.replaceState(null, "", "#" + path + (query ? "?" + query : ""));
  window.dispatchEvent(new Event("hashchange"));
}

export const invoicePath = (id: string) =>
  "/invoices/" + encodeURIComponent(id);
export const orderPath = (id: string) =>
  "/purchase-orders/" + encodeURIComponent(id);

export function recordId(path: string, collection: string) {
  const parts = path.split("/");
  if (parts.length !== 3 || parts[1] !== collection || !parts[2]) return null;
  try {
    return decodeURIComponent(parts[2]);
  } catch {
    return null;
  }
}
