"use client";

import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";

type Execution = {
  id: string;
  state: string;
  blocked_reason: string;
  attempt_count: number;
  diff: string;
  diff_sha256: string;
  review_verdict: string;
  review_summary: string;
  review_findings: { severity: string; file: string; description: string }[];
  approved_at: string | null;
};
type Gate = {
  id: string;
  attempt: number;
  repository: string;
  gate: string;
  status: string;
  exit_code: number | null;
  duration_ms: number;
  log: string;
};
type Live = {
  state: string;
  repository: string;
  gate: string;
  gate_status: string;
  elapsed_seconds: number;
  log: string;
};
function duration(seconds: number) {
  const hours = Math.floor(seconds / 3600);
  const minutes = Math.floor((seconds % 3600) / 60);
  const rest = seconds % 60;
  return `${hours ? `${hours}:` : ""}${String(minutes).padStart(2, "0")}:${String(rest).padStart(2, "0")}`;
}

export default function ExecutionPanel({
  id,
  onChange,
}: {
  id: string;
  onChange: () => void;
}) {
  const [execution, setExecution] = useState<Execution | null>(null);
  const [gates, setGates] = useState<Gate[]>([]);
  const [live, setLive] = useState<Live | null>(null);
  const [events, setEvents] = useState<
    { id: string; kind: string; created_at: string }[]
  >([]);
  const [reason, setReason] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const refresh = useCallback(async () => {
    try {
      const [current, evidence, now, history] = await Promise.all([
        api<Execution>(`api/v1/executions/${id}`),
        api<Gate[]>(`api/v1/executions/${id}/gates`),
        api<Live>(`api/v1/executions/${id}/live`),
        api<{ id: string; kind: string; created_at: string }[]>(
          `api/v1/executions/${id}/events`,
        ),
      ]);
      setExecution(current);
      setGates(evidence);
      setLive(now);
      setEvents(history);
      setError("");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Erro ao carregar execução");
    }
  }, [id]);
  useEffect(() => {
    void refresh();
    const timer = setInterval(() => void refresh(), 2000);
    return () => clearInterval(timer);
  }, [refresh]);
  async function action(suffix: string, body: object = {}) {
    setBusy(true);
    setError("");
    try {
      await api(`api/v1/executions/${id}/${suffix}`, {
        method: "POST",
        body: JSON.stringify(body),
      });
      await refresh();
      onChange();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Ação indisponível");
    } finally {
      setBusy(false);
    }
  }
  if (!execution)
    return <p className="mt-5 text-sm text-slate-500">Carregando execução…</p>;
  return (
    <div className="mt-6 space-y-5 border-t border-[#303642] pt-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h4 className="font-medium">Execução {execution.state}</h4>
          <p className="mt-1 text-xs text-slate-400">
            Tentativa {execution.attempt_count} de 3 ·{" "}
            {execution.blocked_reason || "Concluída com sua aprovação"}
          </p>
        </div>
        {(execution.state === "PREPARED" || execution.state === "RECOVERY") && (
          <button
            disabled={busy || execution.attempt_count >= 3}
            onClick={() => void action("validate")}
            className="rounded-lg bg-lime-300 px-4 py-2 text-sm font-semibold text-black disabled:opacity-50"
          >
            {execution.attempt_count
              ? "Validar correção"
              : "Executar build, lint e testes"}
          </button>
        )}
        {execution.state === "VALIDATING" && (
          <button
            disabled={busy}
            onClick={() => void action("pause")}
            className="rounded-lg border border-[#303642] px-4 py-2 text-sm disabled:opacity-50"
          >
            Pausar
          </button>
        )}
        {execution.state === "PAUSED" && (
          <button
            disabled={busy}
            onClick={() => void action("resume")}
            className="rounded-lg bg-lime-300 px-4 py-2 text-sm font-semibold text-black disabled:opacity-50"
          >
            Retomar
          </button>
        )}
        {!["COMPLETED", "FAILED", "CANCELLED"].includes(execution.state) && (
          <button
            disabled={busy}
            onClick={() => void action("cancel")}
            className="rounded-lg border border-red-400/40 px-4 py-2 text-sm text-red-300 disabled:opacity-50"
          >
            Cancelar
          </button>
        )}
        {execution.state === "BLOCKED" &&
          execution.blocked_reason.startsWith("Revisão") && (
            <button
              disabled={busy}
              onClick={() => void action("review/retry")}
              className="rounded-lg border border-[#303642] px-4 py-2 text-sm disabled:opacity-50"
            >
              Tentar revisão novamente
            </button>
          )}
        {execution.state === "BLOCKED" &&
          execution.blocked_reason.startsWith("Configure") && (
            <button
              disabled={busy}
              onClick={() => void action("review/retry")}
              className="rounded-lg border border-[#303642] px-4 py-2 text-sm disabled:opacity-50"
            >
              Tentar revisão novamente
            </button>
          )}
      </div>
      {error && (
        <p role="alert" className="text-sm text-amber-300">
          {error}
        </p>
      )}
      {live && (
        <section
          className="rounded-lg border border-[#303642] bg-[#0e1118] p-4"
          aria-live="polite"
        >
          <div className="flex flex-wrap items-center justify-between gap-2 text-sm">
            <span>
              Etapa atual:{" "}
              {live.gate
                ? `${live.repository} · ${live.gate} · ${live.gate_status}`
                : execution.state}
            </span>
            <span className="text-slate-400">
              Tempo ativo: {duration(live.elapsed_seconds)}
            </span>
          </div>
          {["VALIDATING", "PAUSED"].includes(execution.state) && (
            <pre className="mt-3 max-h-72 overflow-auto whitespace-pre-wrap break-all text-xs text-slate-300">
              {live.log || "Aguardando saída do runner…"}
            </pre>
          )}
        </section>
      )}
      {events.length > 0 && (
        <details className="rounded-lg border border-[#303642] p-3">
          <summary className="cursor-pointer text-sm">
            Histórico da execução ({events.length} eventos)
          </summary>
          <ol className="mt-3 space-y-1 text-xs text-slate-400">
            {events.map((event) => (
              <li key={event.id}>
                {new Date(event.created_at).toLocaleString("pt-BR")} ·{" "}
                {event.kind}
              </li>
            ))}
          </ol>
        </details>
      )}
      {gates.length > 0 && (
        <div>
          <h4 className="mb-3 text-sm font-medium">Evidências dos gates</h4>
          <div className="space-y-2">
            {gates.map((gate) => (
              <details
                key={gate.id}
                className="rounded-lg border border-[#303642] p-3"
              >
                <summary className="cursor-pointer text-sm">
                  Tentativa {gate.attempt} · {gate.repository || "snapshot"} ·{" "}
                  {gate.gate}:{" "}
                  <span
                    className={
                      gate.status === "PASSED"
                        ? "text-lime-300"
                        : "text-amber-300"
                    }
                  >
                    {gate.status}
                  </span>
                  <span className="ml-2 text-xs text-slate-500">
                    {gate.duration_ms} ms
                  </span>
                </summary>
                <pre className="mt-3 max-h-72 overflow-auto whitespace-pre-wrap break-all bg-[#0e1118] p-3 text-xs text-slate-300">
                  {gate.log || "Sem saída"}
                </pre>
              </details>
            ))}
          </div>
        </div>
      )}
      {execution.review_summary && (
        <section>
          <h4 className="text-sm font-medium">
            Revisão independente · {execution.review_verdict}
          </h4>
          <p className="mt-2 whitespace-pre-wrap text-sm text-slate-300">
            {execution.review_summary}
          </p>
          {execution.review_findings.map((finding, index) => (
            <p
              key={index}
              className="mt-2 rounded-lg border border-amber-400/30 p-3 text-xs text-amber-200"
            >
              {finding.severity} · {finding.file}: {finding.description}
            </p>
          ))}
        </section>
      )}
      {execution.diff && (
        <details
          open={execution.state === "AWAITING_APPROVAL"}
          className="rounded-lg border border-[#303642] p-3"
        >
          <summary className="cursor-pointer text-sm font-medium">
            Diff final · SHA-256 {execution.diff_sha256.slice(0, 16)}…
          </summary>
          <pre className="mt-3 max-h-96 overflow-auto whitespace-pre-wrap break-all bg-[#0e1118] p-3 text-xs text-slate-300">
            {execution.diff}
          </pre>
        </details>
      )}
      {execution.state === "AWAITING_APPROVAL" && (
        <section className="rounded-lg border border-lime-300/30 bg-lime-300/5 p-4">
          <h4 className="text-sm font-medium">
            Sua decisão sobre o diff validado
          </h4>
          <p className="mt-2 text-xs text-slate-400">
            Aprovar conclui apenas o registro no Mimir; não faz merge nem
            deploy.
          </p>
          <div className="mt-4 flex flex-wrap gap-2">
            <button
              disabled={busy}
              onClick={() => void action("approve")}
              className="rounded-lg bg-lime-300 px-4 py-2 text-sm font-semibold text-black disabled:opacity-50"
            >
              Aprovar conclusão
            </button>
            <input
              aria-label="Motivo da rejeição"
              value={reason}
              onChange={(event) => setReason(event.target.value)}
              placeholder="Motivo da rejeição"
              className="min-w-48 flex-1"
            />
            <button
              disabled={busy || reason.trim().length < 3}
              onClick={() => void action("reject", { reason: reason.trim() })}
              className="rounded-lg border border-amber-400/40 px-4 py-2 text-sm text-amber-200 disabled:opacity-50"
            >
              Pedir correção
            </button>
          </div>
        </section>
      )}
      {execution.approved_at && (
        <p className="text-sm text-lime-300">
          Concluído com sua aprovação em{" "}
          {new Date(execution.approved_at).toLocaleString("pt-BR")}.
        </p>
      )}
    </div>
  );
}
