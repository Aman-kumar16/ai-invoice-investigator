const root = "/api/v1";

export class ApiError extends Error {
  constructor(
    message: string,
    public readonly status: number,
  ) {
    super(message);
  }
}

async function responseFor(path: string, init?: RequestInit) {
  let response: Response;
  const timeout = AbortSignal.timeout(30000);
  try {
    response = await fetch(root + path, {
      cache: "no-store",
      credentials: "same-origin",
      ...init,
      signal: init?.signal ? AbortSignal.any([init.signal, timeout]) : timeout,
    });
  } catch {
    if (timeout.aborted && !init?.signal?.aborted) {
      throw new ApiError("The invoice service took too long to respond.", 408);
    }
    throw new Error(
      "Cannot reach the invoice service. Check your connection and try again.",
    );
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new ApiError(
      typeof body?.detail === "string"
        ? body.detail
        : "The invoice service is unavailable. Try again shortly.",
      response.status,
    );
  }
  return response;
}

export async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await responseFor(path, init);
  if (!response.headers.get("content-type")?.includes("application/json"))
    throw new Error("The invoice service did not return invoice data.");
  return response.json();
}

export async function requestPdf(path: string, signal: AbortSignal) {
  const response = await responseFor(path, { signal });
  if (response.headers.get("content-type")?.split(";")[0] !== "application/pdf")
    throw new Error("The invoice service did not return a PDF.");
  return response.blob();
}
