import React from "react";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import SettingsPanel from "../src/components/SettingsPanel";
import BoardsPanel from "../src/components/BoardsPanel";

const saved = {
  organization: "org",
  azure_project: "Projeto",
  local_project_id: null,
  azure_pat_configured: true,
  telegram_bot_configured: false,
  telegram_chat_id: "",
  ollama_base_url: "http://host.docker.internal:11434",
  planner_model: "local-model",
  auto_sync: false,
  sync_interval_seconds: 120,
  initial_sync_done: true,
};
afterEach(() => vi.unstubAllGlobals());
test("settings hides existing tokens and sends replacement only after explicit save", async () => {
  const fetch = vi.fn(async (_url: string, init?: RequestInit) => ({
    ok: true,
    json: async () =>
      init?.method === "PUT"
        ? { ...saved, telegram_bot_configured: true }
        : _url.endsWith("/projects")
          ? []
          : _url.endsWith("/notifications")
            ? { pending: 0, sent: 0, failed: 0, recent_errors: [] }
            : saved,
  }));
  vi.stubGlobal("fetch", fetch);
  render(<SettingsPanel />);
  await screen.findByText(/configurado/);
  expect(screen.getByLabelText(/Personal Access Token/)).toHaveAttribute(
    "type",
    "password",
  );
  fireEvent.change(screen.getByLabelText(/Token do bot/), {
    target: { value: "12345:bot-token" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Salvar configuração" }));
  await waitFor(() =>
    expect(fetch).toHaveBeenCalledWith(
      "/api/backend/api/v1/integrations",
      expect.objectContaining({ method: "PUT" }),
    ),
  );
  const request = fetch.mock.calls.find((call) => call[1]?.method === "PUT");
  expect(request?.[1]?.body).toContain("12345:bot-token");
  expect(request?.[1]?.body).not.toContain("azure_pat");
  await screen.findByText(/tokens foram cifrados/);
  expect(screen.queryByDisplayValue("12345:bot-token")).not.toBeInTheDocument();
});
test("boards shows persisted cards and sends explicit sync request", async () => {
  const card = {
    id: "11111111-1111-1111-1111-111111111111",
    external_id: 42,
    revision: 2,
    title: "Corrigir login",
    state: "Active",
    item_type: "Task",
    priority: 1,
    iteration: "Sprint",
    description: "",
    acceptance_criteria: "",
    relations: [],
  };
  const fetch = vi.fn(async (url: string, init?: RequestInit) => ({
    ok: true,
    json: async () =>
      url.endsWith("/cards")
        ? [card]
        : url.endsWith("/sync")
          ? { scanned: 1, created: 0, updated: 0, notifications_queued: 0 }
          : url.endsWith("/integrations")
            ? saved
            : [],
  }));
  vi.stubGlobal("fetch", fetch);
  render(<BoardsPanel openSettings={() => {}} />);
  await screen.findByText("Corrigir login");
  fireEvent.click(screen.getByRole("button", { name: "Sincronizar" }));
  await screen.findByText(/1 card\(s\) consultados/);
  expect(fetch).toHaveBeenCalledWith(
    "/api/backend/api/v1/cards/sync",
    expect.objectContaining({ method: "POST" }),
  );
});
