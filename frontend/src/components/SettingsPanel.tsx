"use client";
import { useEffect, useState } from "react";
import { Check, Loader2, RefreshCw, Send, ShieldCheck } from "lucide-react";
import {
  api,
  type IntegrationConfig,
  type TelegramChat,
  type Project,
} from "@/lib/api";

const box = "rounded-xl border border-[#252b35] bg-[#12161e] p-6";
const button =
  "inline-flex items-center justify-center gap-2 rounded-lg bg-lime-300 px-4 py-2.5 text-sm font-semibold text-[#18200a] hover:bg-lime-200 disabled:opacity-50";
const secondary =
  "inline-flex items-center gap-2 rounded-lg border border-[#303642] px-3 py-2.5 text-sm text-slate-300 hover:bg-white/5 disabled:opacity-50";
const defaults: IntegrationConfig = {
  organization: "",
  azure_project: "",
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

export default function SettingsPanel() {
  const [config, setConfig] = useState<IntegrationConfig>(defaults);
  const [projects, setProjects] = useState<Project[]>([]);
  const [azurePat, setAzurePat] = useState("");
  const [botToken, setBotToken] = useState("");
  const [clearAzure, setClearAzure] = useState(false);
  const [clearBot, setClearBot] = useState(false);
  const [notifications, setNotifications] = useState<{
    pending: number;
    sent: number;
    failed: number;
    recent_errors: string[];
  } | null>(null);
  const [models, setModels] = useState<{ name: string }[]>([]);
  const [chats, setChats] = useState<TelegramChat[]>([]);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState("");
  useEffect(() => {
    api<{
      pending: number;
      sent: number;
      failed: number;
      recent_errors: string[];
    }>("api/v1/notifications")
      .then(setNotifications)
      .catch(() => {});
    api<Project[]>("api/v1/projects")
      .then(setProjects)
      .catch(() => {});
    api<IntegrationConfig>("api/v1/integrations")
      .then(setConfig)
      .catch((e) => setError(e.message));
  }, []);
  async function action(label: string, fn: () => Promise<string>) {
    setBusy(label);
    setError("");
    setMessage("");
    try {
      setMessage(await fn());
    } catch (e) {
      setError(e instanceof Error ? e.message : "Falha na integração");
    } finally {
      setBusy("");
    }
  }
  async function save(event: React.FormEvent) {
    event.preventDefault();
    await action("save", async () => {
      const body: Record<string, unknown> = {
        organization: config.organization,
        azure_project: config.azure_project,
        local_project_id: config.local_project_id,
        telegram_chat_id: config.telegram_chat_id,
        ollama_base_url: config.ollama_base_url,
        planner_model: config.planner_model,
        auto_sync: config.auto_sync,
        sync_interval_seconds: config.sync_interval_seconds,
      };
      if (azurePat || clearAzure) body.azure_pat = azurePat;
      if (botToken || clearBot) body.telegram_bot_token = botToken;
      const saved = await api<IntegrationConfig>("api/v1/integrations", {
        method: "PUT",
        body: JSON.stringify(body),
      });
      setConfig(saved);
      setAzurePat("");
      setBotToken("");
      setClearAzure(false);
      setClearBot(false);
      return "Configuração salva. Os tokens foram cifrados e não são exibidos novamente.";
    });
  }
  const set = <K extends keyof IntegrationConfig>(
    key: K,
    value: IntegrationConfig[K],
  ) => setConfig((prev) => ({ ...prev, [key]: value }));
  return (
    <div className="max-w-5xl space-y-6">
      <div className="rounded-xl border border-lime-300/20 bg-lime-300/5 p-4 text-sm text-slate-300">
        <ShieldCheck size={18} className="mr-2 inline text-lime-300" />
        Tokens são cifrados antes de serem gravados. A chave de criptografia e o
        token da API ficam no arquivo local <code>.env</code>; nenhum deles
        aparece aqui.
      </div>
      {error && (
        <p
          role="alert"
          className="rounded-lg border border-red-500/30 bg-red-500/5 p-4 text-sm text-red-300"
        >
          {error}
        </p>
      )}
      {message && (
        <p
          role="status"
          className="rounded-lg border border-lime-300/30 bg-lime-300/5 p-4 text-sm text-lime-300"
        >
          {message}
        </p>
      )}
      <form onSubmit={save} className="space-y-6">
        <section className={box}>
          <div className="mb-5">
            <h2 className="text-lg font-medium">Azure DevOps</h2>
            <p className="mt-1 text-sm text-slate-500">
              Cards atribuídos à identidade do token. Use um PAT com permissão
              Work Items: Read.
            </p>
          </div>
          <div className="grid gap-4 md:grid-cols-2">
            <div>
              <label htmlFor="azure-org">Organização</label>
              <input
                id="azure-org"
                value={config.organization}
                onChange={(e) => set("organization", e.target.value)}
                placeholder="minha-organizacao"
              />
            </div>
            <div>
              <label htmlFor="azure-project">Projeto Azure</label>
              <input
                id="azure-project"
                value={config.azure_project}
                onChange={(e) => set("azure_project", e.target.value)}
                placeholder="Meu projeto"
              />
            </div>
          </div>
          <div className="mt-4">
            <label htmlFor="local-project">Projeto local associado</label>
            <select
              id="local-project"
              value={config.local_project_id ?? ""}
              onChange={(e) => set("local_project_id", e.target.value || null)}
            >
              <option value="">Nenhum projeto local</option>
              {projects.map((project) => (
                <option key={project.id} value={project.id}>
                  {project.name}
                </option>
              ))}
            </select>
            <p className="mt-2 text-xs text-slate-500">
              O planejador usa apenas referências de repositórios deste projeto.
            </p>
          </div>
          <div className="mt-4">
            <label htmlFor="azure-pat">
              Personal Access Token{" "}
              {config.azure_pat_configured && (
                <span className="text-lime-300">· configurado</span>
              )}
            </label>
            <input
              id="azure-pat"
              type="password"
              autoComplete="new-password"
              value={azurePat}
              onChange={(e) => {
                setAzurePat(e.target.value);
                setClearAzure(false);
              }}
              placeholder={
                config.azure_pat_configured
                  ? "Deixe vazio para manter o token atual"
                  : "Cole um PAT com escopo de leitura"
              }
            />
          </div>
          {config.azure_pat_configured && (
            <button
              type="button"
              className="mt-2 text-xs text-red-300"
              onClick={() => {
                setAzurePat("");
                setClearAzure(true);
              }}
            >
              Remover PAT ao salvar
            </button>
          )}
          {clearAzure && (
            <p className="mt-2 text-xs text-red-300">
              O PAT será removido ao salvar.
            </p>
          )}
          <div className="mt-4 flex flex-wrap items-center gap-3">
            <button
              type="button"
              disabled={!!busy || !config.azure_pat_configured}
              className={secondary}
              onClick={() =>
                void action("azure", async () => {
                  const r = await api<{ assigned_count: number }>(
                    "api/v1/azure/test",
                  );
                  return `Conexão Azure ativa. ${r.assigned_count} card(s) atribuídos encontrados.`;
                })
              }
            >
              Testar conexão
            </button>
            <label className="inline-label !m-0 flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                className="!w-auto"
                checked={config.auto_sync}
                onChange={(e) => set("auto_sync", e.target.checked)}
              />
              Sincronizar automaticamente
            </label>
            <label className="inline-label !m-0 flex items-center gap-2 text-sm">
              A cada{" "}
              <input
                type="number"
                className="!w-24"
                min={30}
                max={3600}
                value={config.sync_interval_seconds}
                onChange={(e) =>
                  set("sync_interval_seconds", Number(e.target.value))
                }
              />
              segundos
            </label>
          </div>
        </section>
        <section className={box}>
          <h2 className="text-lg font-medium">Ollama local</h2>
          <p className="mt-1 text-sm text-slate-500">
            Execute Ollama no computador. No Docker, o endereço padrão acessa o
            host local.
          </p>
          <div className="mt-5 grid gap-4 md:grid-cols-2">
            <div>
              <label htmlFor="ollama-url">Endereço</label>
              <input
                id="ollama-url"
                value={config.ollama_base_url}
                onChange={(e) => set("ollama_base_url", e.target.value)}
              />
            </div>
            <div>
              <label htmlFor="planner-model">Modelo do planejador</label>
              <select
                id="planner-model"
                value={config.planner_model}
                onChange={(e) => set("planner_model", e.target.value)}
              >
                <option value="">Selecione um modelo instalado</option>
                {config.planner_model &&
                  !models.some((m) => m.name === config.planner_model) && (
                    <option value={config.planner_model}>
                      {config.planner_model}
                    </option>
                  )}
                {models.map((m) => (
                  <option key={m.name} value={m.name}>
                    {m.name}
                  </option>
                ))}
              </select>
            </div>
          </div>
          <button
            type="button"
            disabled={!!busy}
            className={`${secondary} mt-4`}
            onClick={() =>
              void action("models", async () => {
                const result = await api<{ name: string }[]>(
                  "api/v1/ollama/models",
                );
                setModels(result);
                return result.length
                  ? `${result.length} modelo(s) local(is) encontrado(s).`
                  : "Ollama respondeu, mas não há modelos instalados.";
              })
            }
          >
            <RefreshCw size={15} />
            Buscar modelos instalados
          </button>
        </section>
        <section className={box}>
          <h2 className="text-lg font-medium">Telegram no celular</h2>
          <p className="mt-1 text-sm leading-relaxed text-slate-500">
            Crie um bot com @BotFather, cole o token, salve e envie /start ao
            bot no celular. Depois busque seu chat ID. O Mimir enviará avisos de
            novos cards, mudanças de estado e planos gerados.
          </p>
          <div className="mt-5 grid gap-4 md:grid-cols-2">
            <div>
              <label htmlFor="telegram-token">
                Token do bot{" "}
                {config.telegram_bot_configured && (
                  <span className="text-lime-300">· configurado</span>
                )}
              </label>
              <input
                id="telegram-token"
                type="password"
                autoComplete="new-password"
                value={botToken}
                onChange={(e) => {
                  setBotToken(e.target.value);
                  setClearBot(false);
                }}
                placeholder={
                  config.telegram_bot_configured
                    ? "Deixe vazio para manter"
                    : "Token do BotFather"
                }
              />
            </div>
            <div>
              <label htmlFor="telegram-chat">Chat ID</label>
              <input
                id="telegram-chat"
                value={config.telegram_chat_id}
                onChange={(e) => set("telegram_chat_id", e.target.value)}
                placeholder="Ex.: 123456789"
              />
            </div>
          </div>
          {config.telegram_bot_configured && (
            <button
              type="button"
              className="mt-2 text-xs text-red-300"
              onClick={() => {
                setBotToken("");
                setClearBot(true);
              }}
            >
              Remover token do bot ao salvar
            </button>
          )}
          {clearBot && (
            <p className="mt-2 text-xs text-red-300">
              O token do bot será removido ao salvar.
            </p>
          )}
          {chats.length > 0 && (
            <div className="mt-4">
              <label htmlFor="chat-options">Chats encontrados</label>
              <select
                id="chat-options"
                value=""
                onChange={(e) => set("telegram_chat_id", e.target.value)}
              >
                <option value="">Selecione seu celular</option>
                {chats.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name} ({c.id})
                  </option>
                ))}
              </select>
            </div>
          )}
          <div className="mt-4 flex flex-wrap gap-3">
            <button
              type="button"
              className={secondary}
              disabled={!!busy || !config.telegram_bot_configured}
              onClick={() =>
                void action("chats", async () => {
                  const found = await api<TelegramChat[]>(
                    "api/v1/telegram/chats",
                  );
                  setChats(found);
                  return found.length
                    ? "Selecione um chat encontrado e salve."
                    : "Nenhum chat encontrado. Envie /start ao bot no Telegram e tente novamente.";
                })
              }
            >
              Buscar meu chat
            </button>
            <button
              type="button"
              className={secondary}
              disabled={
                !!busy ||
                !config.telegram_bot_configured ||
                !config.telegram_chat_id
              }
              onClick={() =>
                void action("telegram", async () => {
                  await api("api/v1/telegram/test", {
                    method: "POST",
                    body: "{}",
                  });
                  return "Mensagem de teste enviada ao Telegram.";
                })
              }
            >
              <Send size={15} />
              Enviar teste
            </button>
          </div>
          {notifications && (
            <div className="mt-5 border-t border-[#303642] pt-4 text-xs text-slate-400">
              <p>
                Envios: {notifications.sent} concluídos ·{" "}
                {notifications.pending} pendentes · {notifications.failed}{" "}
                falharam
              </p>
              {notifications.recent_errors.map((reason, index) => (
                <p key={index} className="mt-2 text-amber-300">
                  {reason}
                </p>
              ))}
              {notifications.failed > 0 && (
                <button
                  type="button"
                  className={`${secondary} mt-3`}
                  onClick={() =>
                    void action("retry", async () => {
                      const result = await api<{
                        pending: number;
                        sent: number;
                        failed: number;
                        recent_errors: string[];
                      }>("api/v1/notifications/retry", {
                        method: "POST",
                        body: "{}",
                      });
                      setNotifications(result);
                      return "Avisos recolocados na fila para nova tentativa.";
                    })
                  }
                >
                  Tentar envios novamente
                </button>
              )}
              <button
                type="button"
                className="ml-3 text-lime-300"
                onClick={() =>
                  api<{
                    pending: number;
                    sent: number;
                    failed: number;
                    recent_errors: string[];
                  }>("api/v1/notifications")
                    .then(setNotifications)
                    .catch((e) => setError(e.message))
                }
              >
                Atualizar envios
              </button>
            </div>
          )}
        </section>
        <button disabled={!!busy} className={button}>
          {busy === "save" ? (
            <Loader2 size={16} className="animate-spin" />
          ) : (
            <Check size={16} />
          )}
          Salvar configuração
        </button>
      </form>
    </div>
  );
}
