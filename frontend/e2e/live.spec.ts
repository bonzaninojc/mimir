import { expect, test } from "@playwright/test";

test("persists project and repository in the live PostgreSQL stack", async ({
  page,
}) => {
  test.skip(process.env.MIMIR_E2E_LIVE !== "1", "Requires live Compose stack");
  const name = `E2E ${Date.now()}`;
  await page.goto("/");
  await expect(page.getByText("Indisponível", { exact: true })).toHaveCount(0);
  await page.getByRole("button", { name: "Cadastrar projeto" }).click();
  await page.getByLabel("Nome do projeto").fill(name);
  await page
    .getByLabel("Descrição", { exact: true })
    .fill("Cadastro validado por teste ponta a ponta");
  await page.getByRole("button", { name: "Salvar projeto" }).click();
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await page.getByRole("button", { name: "Projetos", exact: true }).click();
  await page.getByRole("button", { name: name, exact: false }).click();
  await page.getByLabel("Nome do repositório").fill("repo-e2e");
  await page
    .getByLabel("URL HTTPS (sem credenciais)")
    .fill("https://example.org/mimir-e2e.git");
  await page.getByRole("button", { name: "Associar repositório" }).click();
  await expect(page.getByText("repo-e2e", { exact: true })).toBeVisible();
  await page.reload();
  await page.getByRole("button", { name: "Projetos", exact: true }).click();
  await page.getByRole("button", { name: name, exact: false }).click();
  await expect(page.getByText("repo-e2e", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Histórico", exact: true }).click();
  await expect(
    page.getByText("repository.created", { exact: true }).first(),
  ).toBeVisible();
});
