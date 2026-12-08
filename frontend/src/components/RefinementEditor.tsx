"use client";

import { useEffect, useState } from "react";
import { Check, Loader2, Sparkles, X } from "lucide-react";
import { api } from "@/lib/api";

type Draft = {
  objective: string;
  confirmed: string[];
  assumptions: string[];
  functional_requirements: string[];
  nonfunctional_requirements: string[];
  missing_information: string[];
  questions: string[];
  risks: string[];
  suggested_acceptance: string[];
  technical_tasks: string[];
  dependencies: string[];
  test_strategy: string[];
};
type Refinement = {
  id: string;
  work_item_id: string;
  model: string;
  content: Draft;
  approved_at: string | null;
  rejected_at: string | null;
  created_at: string;
};
const fields: [keyof Omit<Draft, "objective">, string][] = [
  ["confirmed", "Fatos confirmados"],
  ["assumptions", "Hipóteses"],
  ["functional_requirements", "Requisitos funcionais"],
  ["nonfunctional_requirements", "Requisitos não funcionais"],
  ["missing_information", "Informações ausentes"],
  ["questions", "Perguntas"],
  ["risks", "Riscos"],
  ["suggested_acceptance", "Critérios de aceite sugeridos"],
  ["technical_tasks", "Subtarefas técnicas"],
  ["dependencies", "Dependências"],
  ["test_strategy", "Estratégia de testes"],
];
const primary =
  "inline-flex items-center gap-2 rounded-lg bg-lime-300 px-4 py-2.5 text-sm font-semibold text-[#18200a] disabled:opacity-50";
const secondary =
  "inline-flex items-center gap-2 rounded-lg border border-[#303642] px-3 py-2 text-sm text-slate-300 disabled:opacity-50";

export default function RefinementEditor({
  cardId,
  modelReady,
}: {
  cardId: string;
  modelReady: boolean;
}) {
  const [rows, setRows] = useState<Refinement[]>([]);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  useEffect(() => {
    let active = true;
    setRows([]);
    setDraft(null);
    api<Refinement[]>(`api/v1/cards/${cardId}/refinements`)
      .then((data) => {
        if (active) {
          setRows(data);
          setDraft(data[0]?.content ?? null);
        }
      })
      .catch((e) => {
        if (active)
          setError(
            e instanceof Error ? e.message : "Falha ao carregar refinamentos",
          );
      });
    return () => {
      active = false;
    };
  }, [cardId]);
  const current = rows[0];
  async function perform(
    label: string,
    task: () => Promise<Refinement>,
    success: string,
  ) {
    setBusy(label);
    setError("");
    setMessage("");
    try {
      const item = await task();
      setRows((previous) => [
        item,
        ...previous.filter((row) => row.id !== item.id),
      ]);
      setDraft(item.content);
      setMessage(success);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Falha no refinamento");
    } finally {
      setBusy("");
    }
  }
  return (
    <div className="mt-7 border-t border-[#252b35] pt-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3 className="font-medium">Refinamento do card</h3>
          <p className="mt-1 text-xs text-slate-500">
            Proposta estruturada do Ollama. Revise e edite antes de aprovar.
          </p>
        </div>
        <button
          disabled={!!busy || !modelReady}
          className={primary}
          onClick={() =>
            void perform(
              "generate",
              () =>
                api<Refinement>(`api/v1/cards/${cardId}/refinements`, {
                  method: "POST",
                  body: "{}",
                }),
              "Refinamento proposto para sua revisão.",
            )
          }
        >
          {busy === "generate" ? (
            <Loader2 size={15} className="animate-spin" />
          ) : (
            <Sparkles size={15} />
          )}{" "}
          Gerar refinamento
        </button>
      </div>
      {!modelReady && (
        <p className="mt-3 text-xs text-amber-300">
          Ative o Refinement Agent e configure um modelo nele ou na
          Configuração.
        </p>
      )}
      {error && (
        <p role="alert" className="mt-3 text-sm text-red-300">
          {error}
        </p>
      )}
      {message && (
        <p role="status" className="mt-3 text-sm text-lime-300">
          {message}
        </p>
      )}
      {current && draft && (
        <div className="mt-5 rounded-lg border border-[#303642] p-4">
          <div className="flex justify-between text-xs text-slate-500">
            <span>{current.model}</span>
            <span>
              {current.approved_at
                ? "Aprovado"
                : current.rejected_at
                  ? "Rejeitado"
                  : "Aguardando aprovação"}
            </span>
          </div>
          <div className="mt-4">
            <label htmlFor="ref-objective">Objetivo</label>
            <textarea
              id="ref-objective"
              rows={3}
              maxLength={2000}
              disabled={!!current.approved_at || !!current.rejected_at}
              value={draft.objective}
              onChange={(e) =>
                setDraft({ ...draft, objective: e.target.value })
              }
              className="w-full"
            />
          </div>
          <div className="mt-4 grid gap-4 md:grid-cols-2">
            {fields.map(([key, title]) => (
              <div key={key}>
                <label htmlFor={`ref-${key}`}>{title}</label>
                <textarea
                  id={`ref-${key}`}
                  rows={4}
                  disabled={!!current.approved_at || !!current.rejected_at}
                  value={draft[key].join("\n")}
                  onChange={(e) =>
                    setDraft({
                      ...draft,
                      [key]: e.target.value
                        .split("\n")
                        .map((line) => line.trim())
                        .filter(Boolean),
                    })
                  }
                  className="w-full"
                />
                <p className="mt-1 text-[11px] text-slate-500">
                  Um item por linha
                </p>
              </div>
            ))}
          </div>
          {!current.approved_at && !current.rejected_at && (
            <div className="mt-5 flex flex-wrap gap-2">
              <button
                disabled={!!busy}
                className={secondary}
                onClick={() =>
                  void perform(
                    "save",
                    () =>
                      api<Refinement>(`api/v1/refinements/${current.id}`, {
                        method: "PUT",
                        body: JSON.stringify(draft),
                      }),
                    "Refinamento salvo.",
                  )
                }
              >
                Salvar edição
              </button>
              <button
                disabled={!!busy}
                className={primary}
                onClick={() =>
                  void perform(
                    "approve",
                    async () => {
                      await api<Refinement>(
                        `api/v1/refinements/${current.id}`,
                        { method: "PUT", body: JSON.stringify(draft) },
                      );
                      return api<Refinement>(
                        `api/v1/refinements/${current.id}/approve`,
                        { method: "POST", body: "{}" },
                      );
                    },
                    "Refinamento aprovado. Agora você pode revisar o plano.",
                  )
                }
              >
                <Check size={15} /> Aprovar
              </button>
              <button
                disabled={!!busy}
                className={secondary}
                onClick={() =>
                  void perform(
                    "reject",
                    () =>
                      api<Refinement>(
                        `api/v1/refinements/${current.id}/reject`,
                        { method: "POST", body: "{}" },
                      ),
                    "Refinamento rejeitado. Gere outra proposta quando quiser.",
                  )
                }
              >
                <X size={15} /> Rejeitar
              </button>
            </div>
          )}
        </div>
      )}
      {!current && (
        <p className="mt-4 text-sm text-slate-500">
          Nenhum refinamento proposto para este card.
        </p>
      )}
    </div>
  );
}
