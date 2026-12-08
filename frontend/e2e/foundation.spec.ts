import { expect, test } from "@playwright/test";

test("foundation navigation and empty state without simulated data", async ({
  page,
}) => {
  await page.route("**/api/backend/**", (route) => {
    if (route.request().url().includes("health"))
      return route.fulfill({
        json: {
          status: "ok",
          checks: { database: "ok", redis: "ok", worker: "ok" },
        },
      });
    return route.fulfill({ json: [] });
  });
  await page.goto("/");
  await expect(
    page.getByRole("heading", { name: "Seu desenvolvimento, em perspectiva." }),
  ).toBeVisible();
  await expect(
    page.getByText("Nenhum projeto cadastrado.", { exact: false }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Cadastrar projeto" }).click();
  await expect(page.getByRole("dialog")).toBeVisible();
  await page.getByRole("button", { name: "Fechar", exact: true }).click();
  await page.getByRole("button", { name: "Azure Boards", exact: true }).click();
  await expect(page.getByText("Cards atribuídos a você")).toBeVisible();
});
