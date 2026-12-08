import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import ExecutionPanel from "../src/components/ExecutionPanel";

afterEach(() => vi.unstubAllGlobals());

test("shows the live gate and sends pause and resume actions", async () => {
  let state = "VALIDATING";
  const fetch = vi.fn(async (url: string, init?: RequestInit) => {
    if (init?.method === "POST") {
      state = url.endsWith("/pause") ? "PAUSED" : "VALIDATING";
    }
    const value = url.endsWith("/live")
      ? {
          state,
          repository: "api",
          gate: "robot",
          gate_status: "RUNNING",
          elapsed_seconds: 65,
          log: "Smoke | PASS",
        }
      : url.endsWith("/gates") || url.endsWith("/events")
        ? []
        : {
            id: "one",
            state,
            blocked_reason: "",
            attempt_count: 1,
            diff: "",
            diff_sha256: "",
            review_verdict: "",
            review_summary: "",
            review_findings: [],
            approved_at: null,
          };
    return { ok: true, json: async () => value };
  });
  vi.stubGlobal("fetch", fetch);
  render(<ExecutionPanel id="one" onChange={() => {}} />);
  expect(await screen.findByText(/api · robot · RUNNING/)).toBeInTheDocument();
  expect(screen.getByText(/Tempo ativo: 01:05/)).toBeInTheDocument();
  expect(screen.getByText("Smoke | PASS")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Pausar" }));
  await waitFor(() =>
    expect(fetch).toHaveBeenCalledWith(
      "/api/backend/api/v1/executions/one/pause",
      expect.objectContaining({ method: "POST" }),
    ),
  );
  fireEvent.click(await screen.findByRole("button", { name: "Retomar" }));
  await waitFor(() =>
    expect(fetch).toHaveBeenCalledWith(
      "/api/backend/api/v1/executions/one/resume",
      expect.objectContaining({ method: "POST" }),
    ),
  );
});
