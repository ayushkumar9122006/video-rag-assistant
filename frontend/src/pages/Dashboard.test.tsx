import { screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { App } from "../App";
import { mockApi, renderApp } from "../test/render";

const healthy = { status: "ok", database: true, index_storage: true, worker: true, llm_configured: true };

it("shows live system status", async () => {
  mockApi({ "GET /health/ready": { ...healthy, status: "degraded", worker: false, llm_configured: false } });
  renderApp(<App />);
  expect(await screen.findByText("Worker not running")).toBeVisible();
  expect(screen.getByText("No API key")).toBeVisible();
});

it("explains when the server is unreachable", async () => {
  vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("failed")));
  renderApp(<App />);
  expect(await screen.findByRole("alert")).toHaveTextContent("Cannot reach the server");
});

it("handles unknown addresses", async () => {
  renderApp(<App />, "/nope");
  expect(screen.getByText("Page not found")).toBeVisible();
});
