import type { components } from "./api-types";
export type Project = components["schemas"]["ProjectRead"];
export type Repository = components["schemas"]["RepositoryRead"];
export type Health = components["schemas"]["Health"];
export type Audit = components["schemas"]["AuditRead"];

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`/api/backend/${path}`, {
    ...init,
    headers: { "Content-Type": "application/json", ...init?.headers },
    cache: "no-store",
  });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(
      typeof body.detail === "string"
        ? body.detail
        : `Falha na requisição (${response.status})`,
    );
  }
  return response.json() as Promise<T>;
}

export type IntegrationConfig = components["schemas"]["IntegrationConfigRead"];
export type WorkItem = components["schemas"]["WorkItemRead"];
export type Plan = components["schemas"]["PlanRead"];
export type TelegramChat = components["schemas"]["TelegramChat"];
export type SyncResult = components["schemas"]["SyncResult"];
export type RelatedCard = components["schemas"]["RelatedCard"];
