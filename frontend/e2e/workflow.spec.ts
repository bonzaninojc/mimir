import { expect, test } from "@playwright/test";

test("edits agent instructions and shows factual pipeline stage", async ({
  page,
}) => {
  const id = "11111111-1111-4111-8111-111111111111";
  const cardId = "22222222-2222-4222-8222-222222222222";
  let agent = {
    id,
    key: "planner",
    name: "Planner Agent",
    instructions: "Planeje com testes objetivos.",
    model: "local-model",
    enabled: true,
    created_at: "2026-10-12T12:00:00Z",
    updated_at: "2026-10-12T12:00:00Z",
  };
  await page.route("**/api/backend/**", async (route) => {
    const url = new URL(route.request().url());
    const path = url.pathname.replace("/api/backend/", "");
    if (path === "health/ready")
      return route.fulfill({
        json: {
          status: "ok",
          checks: { database: "ok", redis: "ok", worker: "ok" },
        },
      });
    if (path === "api/v1/agents" && route.request().method() === "GET")
      return route.fulfill({ json: [agent] });
    if (path === `api/v1/agents/${id}` && route.request().method() === "PUT") {
      agent = { ...agent, ...route.request().postDataJSON() };
      return route.fulfill({ json: agent });
    }
    if (path === "api/v1/pipeline")
      return route.fulfill({
        json: [
          {
            card_id: cardId,
            external_id: 42,
            title: "Corrigir login",
            azure_state: "Active",
            stage: "planning",
            refinement_status: "approved",
            plan_status: "proposed",
            blocker: "Aguardando aprovação do plano",
            updated_at: "2026-10-12T12:00:00Z",
          },
        ],
      });
    if (path === "api/v1/ollama/models")
      return route.fulfill({ json: [{ name: "local-model" }] });
    return route.fulfill({ json: [] });
  });
  await page.goto("/");
  await page.getByRole("button", { name: "Agentes", exact: true }).click();
  await page.getByRole("button", { name: /Planner Agent/ }).click();
  await page
    .getByLabel("Instruções do agente")
    .fill("Planeje com critérios de aceite e testes executáveis.");
  await page.getByRole("button", { name: "Salvar agente" }).click();
  await expect(page.getByRole("status")).toContainText("Agente salvo");
  await expect(page.getByLabel("Instruções do agente")).toHaveValue(
    "Planeje com critérios de aceite e testes executáveis.",
  );
  await page.getByRole("button", { name: "Esteira", exact: true }).click();
  await expect(page.getByText("Corrigir login").first()).toBeVisible();
  await expect(
    page.getByText("Próxima ação: Aguardando aprovação do plano."),
  ).toBeVisible();
  await page.getByRole("button", { name: "Qualidade", exact: true }).click();
  await expect(page.getByText("Validação, revisão e entrega")).toBeVisible();
  await expect(page.getByText("Qualidade está no roadmap")).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Abrir esteira" })).toBeVisible();
});

test("reviews, edits and approves structured refinement", async ({ page }) => {
  const cardId = "33333333-3333-4333-8333-333333333333";
  const refinementId = "44444444-4444-4444-8444-444444444444";
  const card = {
    id: cardId,
    external_id: 123,
    revision: 1,
    title: "Melhorar login",
    description: "Permitir acesso",
    acceptance_criteria: "Acesso válido",
    state: "New",
    item_type: "Task",
    priority: 2,
    iteration: "Sprint 1",
    assigned_to: "Julio",
    changed_at: "2026-10-12T12:00:00Z",
    created_at: "2026-10-12T12:00:00Z",
    relations: [],
  };
  let proposal: Record<string, unknown> | null = null;
  await page.route("**/api/backend/**", async (route) => {
    const path = new URL(route.request().url()).pathname.replace(
      "/api/backend/",
      "",
    );
    if (path === "health/ready")
      return route.fulfill({
        json: {
          status: "ok",
          checks: { database: "ok", redis: "ok", worker: "ok" },
        },
      });
    if (path === "api/v1/cards") return route.fulfill({ json: [card] });
    if (path === "api/v1/agents")
      return route.fulfill({
        json: [{ key: "refinement", model: "local-model", enabled: true }],
      });
    if (path === "api/v1/integrations")
      return route.fulfill({
        json: {
          azure_project: "Projeto",
          planner_model: "local-model",
          initial_sync_done: true,
        },
      });
    if (
      path === `api/v1/cards/${cardId}/refinements` &&
      route.request().method() === "GET"
    )
      return route.fulfill({ json: proposal ? [proposal] : [] });
    if (
      path === `api/v1/cards/${cardId}/refinements` &&
      route.request().method() === "POST"
    ) {
      proposal = {
        id: refinementId,
        work_item_id: cardId,
        model: "local-model",
        approved_at: null,
        rejected_at: null,
        created_at: "2026-10-12T12:00:00Z",
        content: {
          objective: "Login seguro",
          confirmed: [],
          assumptions: [],
          functional_requirements: [],
          nonfunctional_requirements: [],
          missing_information: [],
          questions: [],
          risks: [],
          suggested_acceptance: [],
          technical_tasks: [],
          dependencies: [],
          test_strategy: ["Teste de login"],
        },
      };
      return route.fulfill({ json: proposal });
    }
    if (
      path === `api/v1/refinements/${refinementId}` &&
      route.request().method() === "PUT"
    ) {
      proposal = { ...proposal!, content: route.request().postDataJSON() };
      return route.fulfill({ json: proposal });
    }
    if (path === `api/v1/refinements/${refinementId}/approve`) {
      proposal = { ...proposal!, approved_at: "2026-10-12T13:00:00Z" };
      return route.fulfill({ json: proposal });
    }
    return route.fulfill({ json: [] });
  });
  await page.goto("/");
  await page.getByRole("button", { name: "Azure Boards", exact: true }).click();
  await page.getByRole("button", { name: /#123.*Melhorar login/ }).click();
  await page.getByRole("button", { name: "Gerar refinamento" }).click();
  await expect(page.getByLabel("Objetivo")).toHaveValue("Login seguro");
  await page.getByLabel("Objetivo").fill("Login seguro e acessível");
  await page.getByRole("button", { name: "Aprovar", exact: true }).click();
  await expect(
    page.getByText("Refinamento aprovado.", { exact: false }),
  ).toBeVisible();
  await expect(page.getByLabel("Objetivo")).toHaveValue(
    "Login seguro e acessível",
  );
});
