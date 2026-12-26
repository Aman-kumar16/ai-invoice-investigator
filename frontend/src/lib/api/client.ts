const apiOrigin = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/$/, "");
const root = `${apiOrigin}/api/v1`;

export async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(root + path, {
      cache: "no-store",
      credentials: "include",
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
