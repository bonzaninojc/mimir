import { expect, test } from "@playwright/test";

const config = {
  organization: "demo",
  azure_project: "Demo",
  local_project_id: null,
  azure_pat_configured: false,
  telegram_bot_configured: false,
  telegram_chat_id: "",
  ollama_base_url: "http://host.docker.internal:11434",
  planner_model: "",
  auto_sync: false,
  sync_interval_seconds: 120,
  initial_sync_done: false,
};
test("configures tokens without displaying them again", async ({ page }) => {
  let sent: Record<string, unknown> | null = null;
  await page.route("**/api/backend/api/v1/integrations", async (route) => {
    if (route.request().method() === "PUT") {
      sent = JSON.parse(route.request().postData() || "{}");
      return route.fulfill({
        json: {
          ...config,
          organization: "demo",
          azure_pat_configured: true,
          telegram_bot_configured: true,
        },
      });
    }
    return route.fulfill({ json: config });
  });
  await page.route("**/api/backend/api/v1/projects", (route) =>
    route.fulfill({ json: [] }),
  );
  await page.route("**/api/backend/api/v1/notifications", (route) =>
    route.fulfill({
      json: { pending: 0, sent: 0, failed: 0, recent_errors: [] },
    }),
  );
  await page.goto("/");
  await page.getByRole("button", { name: "Configuração" }).click();
  await page.getByLabel("Organização").fill("demo");
  await page.getByLabel("Personal Access Token").fill("sensitive-pat");
  await page.getByLabel("Token do bot").fill("12345:secretbot");
  await page.getByRole("button", { name: "Salvar configuração" }).click();
  await expect(page.getByText(/tokens foram cifrados/)).toBeVisible();
  expect(sent).toMatchObject({
    organization: "demo",
    azure_pat: "sensitive-pat",
    telegram_bot_token: "12345:secretbot",
  });
  await expect(page.getByLabel("Personal Access Token")).toHaveValue("");
  await expect(page.getByLabel("Token do bot")).toHaveValue("");
});
