"use client";

import { useCallback, useEffect, useState } from "react";
import { ArrowRight, RefreshCw } from "lucide-react";
import { api } from "@/lib/api";
import ExecutionPanel from "@/components/ExecutionPanel";

type Stage =
  | "received"
  | "refinement"
  | "planning"
  | "development"
  | "validation"
  | "review"
  | "delivery";
type PipelineCard = {
  card_id: string;
  external_id: number;
  title: string;
  azure_state: string;
  stage: Stage;
  refinement_status: "none" | "proposed" | "approved";
  plan_status: "none" | "proposed" | "approved";
  plan_id: string | null;
  execution_id: string | null;
  execution_state: string | null;
  blocker: string;
  updated_at: string;
};
const stations = [
  { key: "received", name: "Recebido", detail: "Card sincronizado" },
  { key: "refinement", name: "Refinamento", detail: "Requisitos em análise" },
  { key: "planning", name: "Planejamento", detail: "Plano técnico" },
  {
    key: "development",
    name: "Desenvolvimento",
    detail: "Plano e correções",
  },
  { key: "validation", name: "Validação", detail: "Build, lint e testes" },
  { key: "review", name: "Revisão", detail: "Revisor independente" },
  { key: "delivery", name: "Entrega", detail: "Sua aprovação final" },
] as const;

export default function PipelinePanel({
  openCard,
}: {
  openCard: (id: string) => void;
}) {
  const [cards, setCards] = useState<PipelineCard[]>([]);
  const [selected, setSelected] = useState<PipelineCard | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [preparing, setPreparing] = useState(false);
  const refresh = useCallback(async () => {
    try {
      const rows = await api<PipelineCard[]>("api/v1/pipeline");
      setCards(rows);
      setSelected(
        (before) =>
          rows.find((row) => row.card_id === before?.card_id) ??
          rows[0] ??
          null,
      );
      setError("");
    } catch (e) {
      setError(
        e instanceof Error ? e.message : "Não foi possível carregar a esteira",
      );
    } finally {
      setLoading(false);
    }
  }, []);
  useEffect(() => {
    void refresh();
    const timer = setInterval(() => void refresh(), 10000);
    return () => clearInterval(timer);
  }, [refresh]);
  async function prepareExecution() {
    if (!selected?.plan_id) return;
    setPreparing(true);
    setError("");
    try {
      await api(`api/v1/plans/${selected.plan_id}/executions`, {
        method: "POST",
        body: "{}",
      });
      await refresh();
    } catch (e) {
      setError(
        e instanceof Error ? e.message : "Não foi possível preparar a execução",
      );
    } finally {
      setPreparing(false);
    }
  }
  const activeIndex = stations.findIndex((s) => s.key === selected?.stage);
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h2 className="text-lg font-medium">Esteira de desenvolvimento</h2>
          <p className="mt-2 max-w-3xl text-sm text-slate-400">
            Cada card avança conforme eventos persistidos. Os gates rodam em uma
            cópia isolada; logs, diff e revisão ficam disponíveis antes da sua
            aprovação final.
          </p>
        </div>
        <button
          onClick={() => void refresh()}
          className="inline-flex items-center gap-2 rounded-lg border border-[#303642] px-3 py-2 text-sm text-slate-300"
        >
          <RefreshCw size={15} /> Atualizar
        </button>
      </div>
      {error && (
        <p
          role="alert"
          className="rounded-lg border border-red-500/30 p-3 text-sm text-red-300"
        >
          {error}
        </p>
      )}
      <div className="overflow-x-auto pb-3">
        <div className="flex min-w-max gap-3">
          {stations.map((station, index) => {
            const rows = cards.filter((card) => card.stage === station.key);
            return (
              <section
                key={station.key}
                className="w-56 shrink-0 rounded-xl border border-[#303642] bg-[#12161e] p-4"
              >
                <div className="mb-4 flex items-center justify-between">
                  <span className="text-xs font-semibold uppercase tracking-wider text-lime-300">
                    {String(index + 1).padStart(2, "0")}
                  </span>
                  <span className="rounded-full bg-white/5 px-2 py-0.5 text-xs text-slate-400">
                    {rows.length}
                  </span>
                </div>
                <h3 className="text-sm font-medium">{station.name}</h3>
                <p className="mt-1 min-h-9 text-xs text-slate-500">
                  {station.detail}
                </p>
                <div className="mt-4 space-y-2">
                  {rows.map((card) => (
                    <button
                      key={card.card_id}
                      onClick={() => setSelected(card)}
                      className={`w-full rounded-lg border p-3 text-left ${selected?.card_id === card.card_id ? "border-lime-300/50 bg-lime-300/5" : "border-[#303642] bg-[#191e27] hover:border-slate-500"}`}
                    >
                      <span className="text-[11px] text-slate-500">
                        #{card.external_id} · {card.azure_state}
                      </span>
                      <span className="mt-2 line-clamp-3 block text-sm">
                        {card.title}
                      </span>
                    </button>
                  ))}
                  {!rows.length && (
                    <p className="rounded-lg border border-dashed border-[#252b35] p-3 text-xs text-slate-600">
                      Nenhum card
                    </p>
                  )}
                </div>
              </section>
            );
          })}
        </div>
      </div>
      {selected ? (
        <section className="rounded-xl border border-[#303642] bg-[#12161e] p-6">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div>
              <span className="text-xs text-lime-300">
                Card #{selected.external_id}
              </span>
              <h3 className="mt-2 text-lg font-medium">{selected.title}</h3>
            </div>
            <button
              onClick={() => openCard(selected.card_id)}
              className="inline-flex items-center gap-2 rounded-lg bg-lime-300 px-3 py-2 text-sm font-semibold text-black"
            >
              <ArrowRight size={15} /> Abrir card
            </button>
          </div>
          <div className="mt-6 grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
            {stations.map((station, index) => (
              <div
                key={station.key}
                className={`rounded-lg border p-3 text-xs ${index < activeIndex ? "border-lime-300/30 bg-lime-300/5 text-lime-300" : index === activeIndex ? "border-lime-300 text-white" : "border-[#303642] text-slate-500"}`}
              >
                <span className="block font-medium">{station.name}</span>
                <span className="mt-1 block">
                  {selected.execution_state === "COMPLETED"
                    ? "Concluído"
                    : index < activeIndex
                      ? "Concluído"
                      : index === activeIndex
                        ? "Etapa atual"
                        : "Pendente"}
                </span>
              </div>
            ))}
          </div>
          <p className="mt-5 text-sm text-amber-300">
            {selected.execution_state === "COMPLETED"
              ? "Concluído com sua aprovação."
              : `Próxima ação: ${selected.blocker}.`}
          </p>
          {selected.plan_status === "approved" && !selected.execution_id && (
            <button
              disabled={preparing}
              onClick={() => void prepareExecution()}
              className="mt-4 rounded-lg bg-lime-300 px-4 py-2 text-sm font-semibold text-black disabled:opacity-50"
            >
              {preparing ? "Preparando…" : "Preparar execução"}
            </button>
          )}
          {selected.execution_id && (
            <ExecutionPanel
              id={selected.execution_id}
              onChange={() => void refresh()}
            />
          )}
          <p className="mt-2 text-xs text-slate-500">
            Refinamento: {selected.refinement_status} · Plano:{" "}
            {selected.plan_status} · Atualizado:{" "}
            {new Date(selected.updated_at).toLocaleString("pt-BR")}
          </p>
        </section>
      ) : (
        <div className="rounded-xl border border-[#303642] bg-[#12161e] p-8 text-center text-sm text-slate-500">
          {loading
            ? "Carregando esteira…"
            : "Sincronize os cards do Azure Boards para iniciar a esteira."}
        </div>
      )}
    </div>
  );
}
