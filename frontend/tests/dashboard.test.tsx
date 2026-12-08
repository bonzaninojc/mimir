import React from "react";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { beforeEach, expect, test, vi } from "vitest";
import Home from "../src/app/page";

const project = {
  id: "123",
  name: "Projeto real",
  description: "Persistente",
  created_at: "2026-01-01T00:00:00Z",
};
beforeEach(() => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      if (url.includes("health"))
        return {
          ok: false,
          json: async () => ({
            status: "degraded",
            checks: {
              database: "unavailable",
              redis: "ok",
              worker: "unavailable",
            },
          }),
        };
      if (init?.method === "POST")
        return { ok: true, json: async () => project };
      if (url.endsWith("agents") || url.endsWith("ollama/models"))
        return { ok: true, json: async () => [] };
      return {
        ok: true,
        json: async () => (url.endsWith("audit") ? [] : [project]),
      };
    }),
  );
});
test("shows real projects and degraded infrastructure", async () => {
  render(<Home />);
  expect(await screen.findByText("Projeto real")).toBeInTheDocument();
  expect(screen.getAllByText("Indisponível")).toHaveLength(2);
  expect(screen.getByText("Disponível")).toBeInTheDocument();
});
test("saves a project through the API", async () => {
  render(<Home />);
  fireEvent.click(screen.getByRole("button", { name: /Cadastrar projeto/ }));
  fireEvent.change(screen.getByLabelText("Nome do projeto"), {
    target: { value: "Novo" },
  });
  fireEvent.click(screen.getByRole("button", { name: /Salvar projeto/ }));
  await waitFor(() =>
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument(),
  );
  expect(fetch).toHaveBeenCalledWith(
    "/api/backend/api/v1/projects",
    expect.objectContaining({
      method: "POST",
      body: JSON.stringify({ name: "Novo", description: "" }),
    }),
  );
});
test("opens the editable agents panel", async () => {
  render(<Home />);
  fireEvent.click(screen.getByRole("button", { name: "Agentes" }));
  expect(screen.getByText("Agentes do Mimir")).toBeInTheDocument();
  expect(screen.getByLabelText("Instruções do agente")).toBeInTheDocument();
});
test("opens the implemented quality view instead of a planned-phase placeholder", async () => {
  render(<Home />);
  fireEvent.click(screen.getByRole("button", { name: "Qualidade" }));
  expect(
    await screen.findByText("Validação, revisão e entrega"),
  ).toBeInTheDocument();
  expect(
    screen.queryByText(/Qualidade está no roadmap/),
  ).not.toBeInTheDocument();
  expect(
    await screen.findByRole("button", { name: "Abrir esteira" }),
  ).toBeInTheDocument();
});
