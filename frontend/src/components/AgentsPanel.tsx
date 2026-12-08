"use client";

import { useCallback, useEffect, useState } from "react";
import { Loader2, Plus, Save, Trash2 } from "lucide-react";
import { api } from "@/lib/api";

type Agent = {
  id: string;
  key: string;
  name: string;
  instructions: string;
  model: string;
  enabled: boolean;
  created_at: string;
  updated_at: string;
};
type Form = Pick<Agent, "key" | "name" | "instructions" | "model" | "enabled">;
const blank: Form = {
  key: "",
  name: "",
  instructions: "",
  model: "",
  enabled: true,
};
const action =
  "inline-flex items-center justify-center gap-2 rounded-lg bg-lime-300 px-4 py-2.5 text-sm font-semibold text-[#18200a] hover:bg-lime-200 disabled:opacity-50";

export default function AgentsPanel() {
  const [agents, setAgents] = useState<Agent[]>([]);
  const [models, setModels] = useState<string[]>([]);
  const [selected, setSelected] = useState<string>("");
  const [form, setForm] = useState<Form>(blank);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const refresh = useCallback(async () => {
    try {
      const rows = await api<Agent[]>("api/v1/agents");
      setAgents(rows);
      setError("");
    } catch (e) {
      setError(
        e instanceof Error ? e.message : "Não foi possível carregar os agentes",
      );
    }
  }, []);
  useEffect(() => {
    void refresh();
    api<{ name: string }[]>("api/v1/ollama/models")
      .then((rows) => setModels(rows.map((m) => m.name)))
      .catch(() => setModels([]));
  }, [refresh]);
  function choose(agent?: Agent) {
    setSelected(agent?.id ?? "");
    setForm(
      agent
        ? {
            key: agent.key,
            name: agent.name,
            instructions: agent.instructions,
            model: agent.model,
            enabled: agent.enabled,
          }
        : blank,
    );
    setError("");
    setMessage("");
  }
  async function save(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const result = await api<Agent>(
        selected ? `api/v1/agents/${selected}` : "api/v1/agents",
        {
          method: selected ? "PUT" : "POST",
          body: JSON.stringify(form),
        },
      );
      await refresh();
      choose(result);
      setMessage(
        "Agente salvo. As próximas gerações usarão esta configuração.",
      );
    } catch (e) {
      setError(e instanceof Error ? e.message : "Falha ao salvar o agente");
    } finally {
      setBusy(false);
    }
  }
  async function remove() {
    if (
      !selected ||
      !window.confirm(
        `Remover ${form.name}? Histórico já criado permanece salvo.`,
      )
    )
      return;
    setBusy(true);
    setError("");
    try {
      await api<{ deleted: boolean }>(`api/v1/agents/${selected}`, {
        method: "DELETE",
      });
      choose();
      await refresh();
      setMessage("Agente removido.");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Falha ao remover o agente");
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-lg font-medium">Agentes do Mimir</h2>
        <p className="mt-2 max-w-3xl text-sm text-slate-400">
          Edite as instruções e o modelo por papel, adicione agentes ou remova
          os que não usa. Refinement e Planner já participam das gerações; os
          demais ficam disponíveis para as futuras etapas de execução.
        </p>
      </div>
      {error && (
        <p
          role="alert"
          className="rounded-lg border border-red-500/30 p-3 text-sm text-red-300"
        >
          {error}
        </p>
      )}
      {message && (
        <p
          role="status"
          className="rounded-lg border border-lime-300/30 p-3 text-sm text-lime-300"
        >
          {message}
        </p>
      )}
      <div className="grid gap-6 lg:grid-cols-[minmax(230px,.7fr)_1.3fr]">
        <section className="rounded-xl border border-[#252b35] bg-[#12161e] p-5">
          <div className="mb-4 flex items-center justify-between">
            <h3 className="font-medium">{agents.length} agentes</h3>
            <button
              className="inline-flex items-center gap-1 text-sm text-lime-300"
              onClick={() => choose()}
            >
              <Plus size={16} /> Novo
            </button>
          </div>
          <div className="space-y-2">
            {agents.map((agent) => (
              <button
                key={agent.id}
                onClick={() => choose(agent)}
                className={`w-full rounded-lg border p-3 text-left ${selected === agent.id ? "border-lime-300/40 bg-lime-300/5" : "border-[#303642] hover:border-slate-500"}`}
              >
                <span className="block text-sm font-medium">{agent.name}</span>
                <span className="mt-1 block text-xs text-slate-500">
                  {agent.key} · {agent.enabled ? "ativo" : "pausado"}
                  {agent.model ? ` · ${agent.model}` : " · modelo padrão"}
                </span>
              </button>
            ))}
            {!agents.length && (
              <p className="text-sm text-slate-500">
                Nenhum agente cadastrado.
              </p>
            )}
          </div>
        </section>
        <section className="rounded-xl border border-[#252b35] bg-[#12161e] p-6">
          <h3 className="mb-5 font-medium">
            {selected ? "Editar agente" : "Adicionar agente"}
          </h3>
          <form onSubmit={save} className="space-y-4">
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label htmlFor="agent-key">Chave</label>
                <input
                  id="agent-key"
                  required
                  minLength={2}
                  maxLength={80}
                  pattern="[a-z][a-z0-9_-]*"
                  disabled={!!selected}
                  value={form.key}
                  onChange={(e) => setForm({ ...form, key: e.target.value })}
                />
                <p className="mt-1 text-xs text-slate-500">
                  Identificador usado nos planos; não muda após criar.
                </p>
              </div>
              <div>
                <label htmlFor="agent-name">Nome</label>
                <input
                  id="agent-name"
                  required
                  minLength={2}
                  maxLength={120}
                  value={form.name}
                  onChange={(e) => setForm({ ...form, name: e.target.value })}
                />
              </div>
            </div>
            <div>
              <label htmlFor="agent-model">Modelo Ollama</label>
              <input
                id="agent-model"
                list="agent-models"
                maxLength={255}
                value={form.model}
                onChange={(e) => setForm({ ...form, model: e.target.value })}
                placeholder="Vazio: usa o modelo padrão da Configuração"
              />
              <datalist id="agent-models">
                {models.map((model) => (
                  <option key={model} value={model} />
                ))}
              </datalist>
            </div>
            <div>
              <label htmlFor="agent-instructions">Instruções do agente</label>
              <textarea
                id="agent-instructions"
                required
                minLength={10}
                maxLength={20000}
                rows={12}
                value={form.instructions}
                onChange={(e) =>
                  setForm({ ...form, instructions: e.target.value })
                }
                className="w-full"
              />
              <p className="mt-1 text-xs text-slate-500">
                O conteúdo do card continua sendo tratado como dado não
                confiável. Nunca inclua segredos aqui.
              </p>
            </div>
            <label className="flex items-center gap-2 text-sm text-slate-300">
              <input
                type="checkbox"
                checked={form.enabled}
                onChange={(e) =>
                  setForm({ ...form, enabled: e.target.checked })
                }
                className="!w-auto"
              />{" "}
              Agente ativo
            </label>
            <div className="flex flex-wrap items-center gap-3">
              <button disabled={busy} className={action}>
                {busy ? (
                  <Loader2 size={15} className="animate-spin" />
                ) : (
                  <Save size={15} />
                )}{" "}
                Salvar agente
              </button>
              {selected && (
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => void remove()}
                  className="inline-flex items-center gap-2 rounded-lg border border-red-500/30 px-4 py-2.5 text-sm text-red-300 hover:bg-red-500/10"
                >
                  <Trash2 size={15} /> Remover
                </button>
              )}
            </div>
          </form>
        </section>
      </div>
    </div>
  );
}
