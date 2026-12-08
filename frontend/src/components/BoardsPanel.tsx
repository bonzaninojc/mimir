"use client";
import { useCallback, useEffect, useState } from "react";
import {
  ArrowRight,
  Check,
  ExternalLink,
  Loader2,
  RefreshCw,
  Sparkles,
} from "lucide-react";
import {
  api,
  type WorkItem,
  type Plan,
  type SyncResult,
  type IntegrationConfig,
  type RelatedCard,
} from "@/lib/api";
import RefinementEditor from "@/components/RefinementEditor";

type PlanContent = {
  objective: string;
  confirmed: string[];
  assumptions: string[];
  questions: string[];
  risks: string[];
  validation: string[];
  steps: {
    title: string;
    agent: string;
    done_when: string;
    depends_on: number[];
    files: string[];
  }[];
};
const planContent = (plan: Plan) => plan.content as PlanContent;

const box = "rounded-xl border border-[#252b35] bg-[#12161e] p-6";
const button =
  "inline-flex items-center justify-center gap-2 rounded-lg bg-lime-300 px-4 py-2.5 text-sm font-semibold text-[#18200a] hover:bg-lime-200 disabled:opacity-50";
const secondary =
  "inline-flex items-center gap-2 rounded-lg border border-[#303642] px-3 py-2.5 text-sm text-slate-300 hover:bg-white/5 disabled:opacity-50";

export default function BoardsPanel({
  openSettings,
  focusCardId,
}: {
  openSettings: () => void;
  focusCardId?: string;
}) {
  const [cards, setCards] = useState<WorkItem[]>([]);
  const [selected, setSelected] = useState<WorkItem | null>(null);
  const [plans, setPlans] = useState<Plan[]>([]);
  const [related, setRelated] = useState<RelatedCard[]>([]);
  const [comments, setComments] = useState<
    { text: string; createdDate: string }[]
  >([]);
  const [config, setConfig] = useState<IntegrationConfig | null>(null);
  const [agents, setAgents] = useState<
    { key: string; model: string; enabled: boolean }[]
  >([]);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState("");
  const [stateFilter, setStateFilter] = useState("");
  const [typeFilter, setTypeFilter] = useState("");
  const [priorityFilter, setPriorityFilter] = useState("");
  const [iterationFilter, setIterationFilter] = useState("");
  const refresh = useCallback(async () => {
    try {
      const [items, settings] = await Promise.all([
        api<WorkItem[]>("api/v1/cards"),
        api<IntegrationConfig>("api/v1/integrations"),
      ]);
      setCards(items);
      setConfig(settings);
      setSelected(
        (previous) =>
          items.find((c) => c.id === focusCardId) ??
          (previous ? (items.find((c) => c.id === previous.id) ?? null) : null),
      );
      setError("");
    } catch (e) {
      setError(
        e instanceof Error ? e.message : "Não foi possível carregar cards",
      );
    }
  }, [focusCardId]);
  useEffect(() => {
    void refresh();
    api<{ key: string; model: string; enabled: boolean }[]>("api/v1/agents")
      .then(setAgents)
      .catch(() => setAgents([]));
    const timer = setInterval(() => {
      void refresh();
    }, 20000);
    return () => clearInterval(timer);
  }, [refresh]);
  useEffect(() => {
    if (!selected) {
      setPlans([]);
      setComments([]);
      setRelated([]);
      return;
    }
    let active = true;
    if (selected.relations.length)
      api<RelatedCard[]>(`api/v1/cards/${selected.id}/related`)
        .then((r) => {
          if (active) setRelated(r);
        })
        .catch(() => {
          if (active) setRelated([]);
        });
    else setRelated([]);
    api<Plan[]>(`api/v1/cards/${selected.id}/plans`)
      .then((p) => {
        if (active) setPlans(p);
      })
      .catch(() => {});
    api<{ text: string; createdDate: string }[]>(
      `api/v1/cards/${selected.id}/comments`,
    )
      .then((c) => {
        if (active) setComments(c);
      })
      .catch(() => {
        if (active) setComments([]);
      });
    return () => {
      active = false;
    };
  }, [selected?.id]);
  async function run(label: string, fn: () => Promise<string>) {
    setBusy(label);
    setError("");
    setMessage("");
    try {
      setMessage(await fn());
    } catch (e) {
      setError(e instanceof Error ? e.message : "Falha ao consultar o serviço");
    } finally {
      setBusy("");
    }
  }
  const visible = cards.filter(
    (c) =>
      (!stateFilter || c.state === stateFilter) &&
      (!typeFilter || c.item_type === typeFilter) &&
      (!priorityFilter || String(c.priority) === priorityFilter) &&
      (!iterationFilter || c.iteration === iterationFilter),
  );
  const states = [...new Set(cards.map((c) => c.state))].sort();
  const types = [...new Set(cards.map((c) => c.item_type))].sort();
  const priorities = [
    ...new Set(
      cards.map((c) => c.priority).filter((p): p is number => p !== null),
    ),
  ].sort();
  const iterations = [
    ...new Set(cards.map((c) => c.iteration).filter(Boolean)),
  ].sort();
  const refinementAgent = agents.find((agent) => agent.key === "refinement");
  const plannerAgent = agents.find((agent) => agent.key === "planner");
  const canRefine = !!(
    refinementAgent?.enabled &&
    (refinementAgent.model || config?.planner_model)
  );
  const canPlan = !!(
    plannerAgent?.enabled &&
    (plannerAgent.model || config?.planner_model)
  );
  return (
    <div className="space-y-6">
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
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-lg font-medium">Cards atribuídos a você</h2>
          <p className="mt-1 text-sm text-slate-500">
            Sincronizados do projeto{" "}
            {config?.azure_project || "Azure não configurado"}.{" "}
            {config?.initial_sync_done
              ? "Primeira sincronização concluída."
              : "A primeira sincronização estabelece a base sem disparar avisos antigos."}
          </p>
        </div>
        <div className="flex gap-2">
          <button className={secondary} onClick={openSettings}>
            Configurar conexão
          </button>
          <button
            disabled={!!busy || !config?.azure_pat_configured}
            className={button}
            onClick={() =>
              void run("sync", async () => {
                const result = await api<SyncResult>("api/v1/cards/sync", {
                  method: "POST",
                  body: "{}",
                });
                await refresh();
                return `${result.scanned} card(s) consultados, ${result.created} novo(s), ${result.updated} atualizado(s), ${result.notifications_queued} aviso(s) preparados.`;
              })
            }
          >
            {busy === "sync" ? (
              <Loader2 size={16} className="animate-spin" />
            ) : (
              <RefreshCw size={16} />
            )}
            Sincronizar
          </button>
        </div>
      </div>
      <div className="grid gap-6 lg:grid-cols-[minmax(290px,0.85fr)_1.4fr]">
        <section className={box}>
          <div className="mb-4 flex items-center justify-between gap-3">
            <span className="text-sm text-slate-400">
              {visible.length} card(s)
            </span>
            <select
              aria-label="Filtrar por estado"
              className="!w-auto"
              value={stateFilter}
              onChange={(e) => setStateFilter(e.target.value)}
            >
              <option value="">Todos os estados</option>
              {states.map((s) => (
                <option key={s} value={s}>
                  {s}
                </option>
              ))}
            </select>
          </div>
          <div className="mb-4 grid grid-cols-1 gap-2 sm:grid-cols-3 lg:grid-cols-1 xl:grid-cols-3">
            <select
              aria-label="Filtrar por tipo"
              value={typeFilter}
              onChange={(e) => setTypeFilter(e.target.value)}
            >
              <option value="">Todos os tipos</option>
              {types.map((t) => (
                <option key={t} value={t}>
                  {t}
                </option>
              ))}
            </select>
            <select
              aria-label="Filtrar por prioridade"
              value={priorityFilter}
              onChange={(e) => setPriorityFilter(e.target.value)}
            >
              <option value="">Prioridades</option>
              {priorities.map((p) => (
                <option key={p} value={p}>
                  {p}
                </option>
              ))}
            </select>
            <select
              aria-label="Filtrar por iteração"
              value={iterationFilter}
              onChange={(e) => setIterationFilter(e.target.value)}
            >
              <option value="">Iterações</option>
              {iterations.map((i) => (
                <option key={i} value={i}>
                  {i}
                </option>
              ))}
            </select>
          </div>
          <div className="max-h-[650px] space-y-2 overflow-y-auto">
            {visible.map((item) => (
              <button
                key={item.id}
                onClick={() => setSelected(item)}
                className={`w-full rounded-lg border p-4 text-left ${selected?.id === item.id ? "border-lime-300/40 bg-lime-300/5" : "border-[#252b35] hover:border-[#424b59]"}`}
              >
                <div className="flex items-center justify-between text-xs text-slate-500">
                  <span>
                    #{item.external_id} · {item.item_type}
                  </span>
                  <span>{item.state}</span>
                </div>
                <p className="mt-2 text-sm font-medium">{item.title}</p>
                <p className="mt-2 text-xs text-slate-500">{item.iteration}</p>
              </button>
            ))}
            {!visible.length && (
              <p className="py-8 text-center text-sm text-slate-500">
                Nenhum card sincronizado para este filtro.
              </p>
            )}
          </div>
        </section>
        <section className={box}>
          {selected ? (
            <>
              <div className="flex items-start justify-between gap-4">
                <div>
                  <div className="text-xs text-lime-300">
                    Card #{selected.external_id} · Revisão {selected.revision}
                  </div>
                  <h2 className="mt-2 text-xl font-semibold">
                    {selected.title}
                  </h2>
                  <p className="mt-2 text-sm text-slate-400">
                    {selected.item_type} · {selected.state} · Prioridade{" "}
                    {selected.priority ?? "—"}
                  </p>
                </div>
                <ArrowRight size={18} className="shrink-0 text-slate-500" />
              </div>
              <div className="mt-6 space-y-5 border-t border-[#252b35] pt-5">
                <div>
                  <h3 className="text-sm font-medium">Descrição</h3>
                  <p className="mt-2 max-h-48 overflow-auto whitespace-pre-wrap text-sm leading-relaxed text-slate-400">
                    {selected.description || "Sem descrição"}
                  </p>
                </div>
                <div>
                  <h3 className="text-sm font-medium">Critérios de aceite</h3>
                  <p className="mt-2 max-h-48 overflow-auto whitespace-pre-wrap text-sm leading-relaxed text-slate-400">
                    {selected.acceptance_criteria || "Não informados"}
                  </p>
                </div>
                <div>
                  <h3 className="text-sm font-medium">Relacionamentos</h3>
                  <p className="mt-2 text-sm text-slate-400">
                    {selected.relations.length
                      ? selected.relations
                          .map((r) => `#${r.id} (${r.type})`)
                          .join(", ")
                      : "Nenhum"}
                  </p>
                  {related.map((item) => (
                    <div
                      key={item.external_id}
                      className="mt-2 rounded-lg bg-[#0c0f14] p-3 text-xs text-slate-400"
                    >
                      #{item.external_id} · {item.title} · {item.state}
                    </div>
                  ))}
                </div>
                <div>
                  <h3 className="text-sm font-medium">Comentários recentes</h3>
                  {comments.length ? (
                    comments.map((c, i) => (
                      <p
                        key={i}
                        className="mt-2 rounded-lg bg-[#0c0f14] p-3 text-sm text-slate-400"
                      >
                        {c.text}
                      </p>
                    ))
                  ) : (
                    <p className="mt-2 text-sm text-slate-500">
                      Nenhum comentário disponível.
                    </p>
                  )}
                </div>
              </div>
              <RefinementEditor cardId={selected.id} modelReady={canRefine} />
              <div className="mt-7 border-t border-[#252b35] pt-6">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <h3 className="font-medium">Planejamento local</h3>
                    <p className="mt-1 text-xs text-slate-500">
                      Proposta gerada pelo modelo Ollama selecionado; precisa da
                      sua aprovação.
                    </p>
                  </div>
                  <button
                    className={button}
                    disabled={!!busy || !canPlan}
                    onClick={() =>
                      void run("plan", async () => {
                        const plan = await api<Plan>(
                          `api/v1/cards/${selected.id}/plans`,
                          { method: "POST", body: "{}" },
                        );
                        setPlans((p) => [plan, ...p]);
                        return "Plano proposto e aviso preparado para Telegram.";
                      })
                    }
                  >
                    {busy === "plan" ? (
                      <Loader2 size={15} className="animate-spin" />
                    ) : (
                      <Sparkles size={15} />
                    )}
                    Gerar plano
                  </button>
                </div>
                {!canPlan && (
                  <p className="mt-3 text-xs text-amber-300">
                    Ative o Planner Agent e selecione um modelo Ollama nele ou
                    na Configuração.
                  </p>
                )}
                {plans.map((plan) => (
                  <div
                    key={plan.id}
                    className="mt-5 rounded-lg border border-[#303642] p-4"
                  >
                    <div className="flex justify-between text-xs text-slate-500">
                      <span>{plan.model}</span>
                      <span>
                        {plan.approved_at ? "Aprovado" : "Aguardando aprovação"}
                      </span>
                    </div>
                    <p className="mt-3 text-sm">
                      {planContent(plan).objective}
                    </p>
                    <ol className="mt-3 list-inside list-decimal space-y-2 text-sm text-slate-400">
                      {planContent(plan).steps?.map(
                        (
                          step: {
                            title: string;
                            agent: string;
                            done_when: string;
                          },
                          i: number,
                        ) => (
                          <li key={i}>
                            {step.title} · {step.agent}
                            <p className="ml-5 text-xs text-slate-500">
                              Concluído quando: {step.done_when}
                            </p>
                          </li>
                        ),
                      )}
                    </ol>
                    <details className="mt-4 rounded-lg bg-[#0c0f14] p-3 text-xs text-slate-400">
                      <summary className="cursor-pointer text-slate-200">
                        Fatos, hipóteses, riscos e validação
                      </summary>
                      <div className="mt-3 space-y-3">
                        {(
                          [
                            ["Confirmado", planContent(plan).confirmed],
                            ["Hipóteses", planContent(plan).assumptions],
                            ["Perguntas", planContent(plan).questions],
                            ["Riscos", planContent(plan).risks],
                            ["Validação", planContent(plan).validation],
                          ] as [string, string[]][]
                        ).map(([label, values]) => (
                          <div key={label}>
                            <strong className="text-slate-300">{label}</strong>
                            <p className="mt-1 whitespace-pre-wrap">
                              {values.length
                                ? values.join(" • ")
                                : "Nenhum item informado"}
                            </p>
                          </div>
                        ))}
                      </div>
                    </details>
                    {!plan.approved_at && (
                      <button
                        className={`${secondary} mt-4`}
                        onClick={() =>
                          void run("approve", async () => {
                            const approved = await api<Plan>(
                              `api/v1/plans/${plan.id}/approve`,
                              { method: "POST", body: "{}" },
                            );
                            setPlans((p) =>
                              p.map((item) =>
                                item.id === plan.id ? approved : item,
                              ),
                            );
                            return "Plano aprovado. A execução de código será habilitada na fase de execução.";
                          })
                        }
                      >
                        <Check size={15} />
                        Aprovar plano
                      </button>
                    )}
                  </div>
                ))}
              </div>
            </>
          ) : (
            <div className="flex min-h-80 items-center justify-center text-center text-sm text-slate-500">
              Selecione um card para ver detalhes e propor um plano.
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
