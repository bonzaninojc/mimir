"use client";

import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";
import ExecutionPanel from "@/components/ExecutionPanel";

type QualityRun = {
  card_id: string;
  external_id: number;
  title: string;
  execution_id: string | null;
  execution_state: string | null;
  updated_at: string;
};

const labels: Record<string, string> = {
  PREPARED: "Pronta para validar",
  VALIDATING: "Validando",
  PAUSED: "Pausada",
  REVIEWING: "Em revisão",
  RECOVERY: "Correção necessária",
  AWAITING_APPROVAL: "Aguardando sua aprovação",
  COMPLETED: "Concluída",
  BLOCKED: "Bloqueada",
  FAILED: "Falhou",
  CANCELLED: "Cancelada",
};

export default function QualityPanel({
  openPipeline,
}: {
  openPipeline: () => void;
}) {
  const [runs, setRuns] = useState<QualityRun[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const refresh = useCallback(async () => {
    try {
      const cards = await api<QualityRun[]>("api/v1/pipeline");
      const current = cards.filter((card) => card.execution_id);
      setRuns(current);
      setSelectedId((previous) =>
        current.some((card) => card.execution_id === previous)
          ? previous
          : (current[0]?.execution_id ?? null),
      );
      setError("");
    } catch (e) {
      setError(
        e instanceof Error ? e.message : "Falha ao carregar a qualidade",
      );
    } finally {
      setLoading(false);
    }
  }, []);
  useEffect(() => {
    void refresh();
    const timer = setInterval(() => void refresh(), 5000);
    return () => clearInterval(timer);
  }, [refresh]);

  const pending = runs.filter(
    (run) => run.execution_state === "AWAITING_APPROVAL",
  ).length;
  const needsWork = runs.filter((run) =>
    ["RECOVERY", "BLOCKED", "FAILED"].includes(run.execution_state ?? ""),
  ).length;
  const completed = runs.filter(
    (run) => run.execution_state === "COMPLETED",
  ).length;

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-lg font-medium">Validação, revisão e entrega</h2>
        <p className="mt-2 text-sm text-slate-400">
          Acompanhe gates de build, lint, testes e Robot Framework quando houver
          suítes, revisão independente e sua aprovação final.
        </p>
      </div>
      <div className="grid gap-3 sm:grid-cols-3">
        {[
          ["Aguardando aprovação", pending],
          ["Precisam de atenção", needsWork],
          ["Concluídas", completed],
        ].map(([name, count]) => (
          <div
            key={name}
            className="rounded-xl border border-[#303642] bg-[#12161e] p-4"
          >
            <p className="text-xs text-slate-400">{name}</p>
            <p className="mt-2 text-2xl font-semibold">{count}</p>
          </div>
        ))}
      </div>
      {error && (
        <p role="alert" className="text-sm text-amber-300">
          {error}
        </p>
      )}
      {runs.length ? (
        <div className="grid gap-4 lg:grid-cols-[minmax(15rem,20rem)_minmax(0,1fr)]">
          <div className="space-y-2">
            {runs.map((run) => (
              <button
                key={run.execution_id}
                onClick={() => setSelectedId(run.execution_id)}
                className={`w-full rounded-lg border p-3 text-left ${selectedId === run.execution_id ? "border-lime-300/50 bg-lime-300/5" : "border-[#303642] bg-[#12161e]"}`}
              >
                <span className="block text-xs text-lime-300">
                  Card #{run.external_id}
                </span>
                <span className="mt-1 block text-sm">{run.title}</span>
                <span className="mt-2 block text-xs text-slate-400">
                  {labels[run.execution_state ?? ""] ?? run.execution_state}
                </span>
              </button>
            ))}
          </div>
          {selectedId && (
            <section className="rounded-xl border border-[#303642] bg-[#12161e] p-5">
              <ExecutionPanel id={selectedId} onChange={() => void refresh()} />
            </section>
          )}
        </div>
      ) : (
        <section className="rounded-xl border border-[#303642] bg-[#12161e] p-8 text-center">
          <p className="text-sm text-slate-300">
            {loading
              ? "Carregando execuções…"
              : "Nenhuma execução preparada ainda."}
          </p>
          {!loading && (
            <button
              onClick={openPipeline}
              className="mt-4 rounded-lg bg-lime-300 px-4 py-2 text-sm font-semibold text-black"
            >
              Abrir esteira
            </button>
          )}
        </section>
      )}
    </div>
  );
}
