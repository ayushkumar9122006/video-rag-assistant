import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import type { ReactElement } from "react";
import { MemoryRouter } from "react-router";
import { vi } from "vitest";

export function renderApp(ui: ReactElement, path = "/") {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>{ui}</MemoryRouter>
    </QueryClientProvider>,
  );
}

type Reply = unknown | ((body: unknown) => unknown);

/** Answer API calls by "METHOD /path". Unlisted calls fail loudly. */
export function mockApi(routes: Record<string, Reply>) {
  const calls: { key: string; body: unknown }[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init: RequestInit = {}) => {
      const key = `${init.method} ${url.replace("/api/v1", "")}`;
      const body = typeof init.body === "string" ? JSON.parse(init.body) : init.body;
      calls.push({ key, body });
      if (!(key in routes)) throw new Error(`Unexpected call: ${key}`);
      const route = routes[key];
      const reply = typeof route === "function" ? route(body) : route;
      if (reply instanceof Response) return reply;
      return Response.json(reply ?? null);
    }),
  );
  return calls;
}

export function apiError(status: number, code: string, message: string) {
  return Response.json({ error: { code, message, details: {} } }, { status });
}
