/** An error already phrased for the person using the app. */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    message: string,
  ) {
    super(message);
  }
}

export async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const isForm = body instanceof FormData;
  let response: Response;
  try {
    response = await fetch(`/api/v1${path}`, {
      method,
      headers: body !== undefined && !isForm ? { "Content-Type": "application/json" } : undefined,
      body: body === undefined ? undefined : isForm ? body : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, "network", "Cannot reach the server. Check that it is running.");
  }
  if (response.status === 204) return undefined as T;
  const data = await response.json().catch(() => undefined);
  // Readiness reports its details with a 503.
  if (response.ok || path === "/health/ready") {
    if (data !== undefined) return data as T;
  }
  throw new ApiError(
    response.status,
    data?.error?.code ?? "unknown",
    data?.error?.message ?? `The server returned an error (${response.status}).`,
  );
}
