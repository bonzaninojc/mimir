import { expect, test } from "@playwright/test";

test("maps and indexes a local source then prepares an approved plan", async ({
  page,
}) => {
  const projectId = "11111111-1111-4111-8111-111111111111";
  const repoId = "22222222-2222-4222-8222-222222222222";
  const planId = "33333333-3333-4333-8333-333333333333";
  const cardId = "44444444-4444-4444-8444-444444444444";
  const project = {
    id: projectId,
    name: "Loja",
    description: "",
    created_at: "2026-10-12T12:00:00Z",
  };
  let repo = {
    id: repoId,
    project_id: projectId,
    name: "api",
    url: "https://example.org/api.git",
    default_branch: "main",
    source_subpath: "",
    created_at: "2026-10-12T12:00:00Z",
  };
  let indexed = false;
  let prepared = false;
  let executionState = "PREPARED";
  await page.route("**/api/backend/**", async (route) => {
    const path = new URL(route.request().url()).pathname.replace(
      "/api/backend/",
      "",
    );
    if (path === "health/ready")
      return route.fulfill({
        json: { status: "ok", checks: { database: "ok" } },
      });
    if (path === "api/v1/projects") return route.fulfill({ json: [project] });
    if (path === `api/v1/projects/${projectId}/repositories`)
      return route.fulfill({ json: [repo] });
    if (path === `api/v1/repositories/${repoId}/source`) {
      repo = {
        ...repo,
        source_subpath: route.request().postDataJSON().subpath,
      };
      return route.fulfill({ json: repo });
    }
    if (path === `api/v1/repositories/${repoId}/index`) {
      indexed = true;
      return route.fulfill({
        json: { scanned: 1, created: 1, updated: 0, removed: 0 },
      });
    }
    if (path === `api/v1/repositories/${repoId}/memory`)
      return route.fulfill({
        json: indexed
          ? [
              {
                id: "source",
                path: "src/main.py",
                language: "py",
                sha256: "abc",
                excerpt: "def main(): pass",
                indexed_at: "2026-10-12T12:00:00Z",
              },
            ]
          : [],
      });
    if (path === `api/v1/plans/${planId}/executions`) {
      prepared = true;
      return route.fulfill({
        status: 201,
        json: { id: "execution", state: "PREPARED" },
      });
    }
    if (path === "api/v1/executions/execution/validate") {
      executionState = "AWAITING_APPROVAL";
      return route.fulfill({ json: { state: executionState } });
    }
    if (path === "api/v1/executions/execution/approve") {
      executionState = "COMPLETED";
      return route.fulfill({ json: { state: executionState } });
    }
    if (path === "api/v1/executions/execution")
      return route.fulfill({
        json: {
          id: "execution",
          state: executionState,
          blocked_reason:
            executionState === "PREPARED"
              ? "Aguardando gates"
              : "Aguardando sua aprovação do diff final",
          attempt_count: executionState === "PREPARED" ? 0 : 1,
          diff:
            executionState === "PREPARED"
              ? ""
              : "diff --git a/main.py b/main.py\n+return 2",
          diff_sha256: "abc123",
          review_verdict: "approve",
          review_summary:
            executionState === "PREPARED" ? "" : "Mudança correta",
          review_findings: [],
          approved_at:
            executionState === "COMPLETED" ? "2026-10-13T12:00:00Z" : null,
        },
      });
    if (path === "api/v1/executions/execution/gates")
      return route.fulfill({
        json:
          executionState === "PREPARED"
            ? []
            : [
                {
                  id: "gate",
                  attempt: 1,
                  repository: "api",
                  gate: "test",
                  status: "PASSED",
                  exit_code: 0,
                  duration_ms: 25,
                  log: "1 passed",
                },
              ],
      });
    if (path === "api/v1/pipeline")
      return route.fulfill({
        json: [
          {
            card_id: cardId,
            external_id: 42,
            title: "Corrigir login",
            azure_state: "Active",
            stage:
              executionState === "COMPLETED" ||
              executionState === "AWAITING_APPROVAL"
                ? "delivery"
                : "development",
            refinement_status: "approved",
            plan_status: "approved",
            plan_id: planId,
            execution_id: prepared ? "execution" : null,
            execution_state: prepared ? executionState : null,
            blocker: prepared
              ? "Aguardando executor isolado e gates de qualidade"
              : "Preparar execução com contexto indexado",
            updated_at: "2026-10-12T12:00:00Z",
          },
        ],
      });
    return route.fulfill({ json: [] });
  });
  await page.goto("/");
  await page.getByRole("button", { name: "Projetos", exact: true }).click();
  await page.getByRole("button", { name: "Loja" }).click();
  await page.getByLabel("Pasta dentro de repositories/").fill("loja-api");
  await page.getByRole("button", { name: "Vincular pasta" }).click();
  await expect(page.getByText("Pasta vinculada: loja-api")).toBeVisible();
  await page.getByRole("button", { name: "Indexar agora" }).click();
  await expect(page.getByText("1 lidos · 1 novos")).toBeVisible();
  await page.getByRole("button", { name: "Memória", exact: true }).click();
  await page.getByLabel("Repositório indexado").selectOption(repoId);
  await expect(page.getByText("src/main.py")).toBeVisible();
  await page.getByRole("button", { name: "Esteira", exact: true }).click();
  await page.getByRole("button", { name: "Preparar execução" }).click();
  await expect(
    page.getByRole("button", { name: "Executar build, lint e testes" }),
  ).toBeVisible();
  await page
    .getByRole("button", { name: "Executar build, lint e testes" })
    .click();
  await expect(page.getByText("Mudança correta")).toBeVisible();
  await page.getByText("Tentativa 1 · api · test:").click();
  await expect(page.getByText("1 passed")).toBeVisible();
  await page.getByRole("button", { name: "Aprovar conclusão" }).click();
  await expect(
    page.getByText("Concluído com sua aprovação.", { exact: true }),
  ).toBeVisible();
});
