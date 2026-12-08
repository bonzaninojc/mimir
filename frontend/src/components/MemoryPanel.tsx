"use client";

import { useCallback, useEffect, useState } from "react";
import { api, type Project, type Repository } from "@/lib/api";

type MemorySource = {
  id: string;
  path: string;
  sha256: string;
  language: string;
  excerpt: string;
  indexed_at: string;
};

export default function MemoryPanel({ projects }: { projects: Project[] }) {
  const [repositories, setRepositories] = useState<Repository[]>([]);
  const [selected, setSelected] = useState<string>("");
  const [sources, setSources] = useState<MemorySource[]>([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  useEffect(() => {
    void Promise.all(
      projects.map((project) =>
        api<Repository[]>(`api/v1/projects/${project.id}/repositories`),
      ),
    )
      .then((groups) => setRepositories(groups.flat()))
      .catch((e) =>
        setError(
          e instanceof Error ? e.message : "Erro ao carregar repositórios",
        ),
      );
  }, [projects]);
  const loadSources = useCallback(async (id: string) => {
    if (!id) {
      setSources([]);
      return;
    }
    setLoading(true);
    try {
      setSources(await api<MemorySource[]>(`api/v1/repositories/${id}/memory`));
      setError("");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Erro ao carregar fontes");
    } finally {
      setLoading(false);
    }
  }, []);
  return (
    <section className="rounded-xl border border-[#303642] bg-[#12161e] p-6">
      <h2 className="text-lg font-medium">Memória do código</h2>
      <p className="mt-2 text-sm text-slate-400">
        Fontes locais indexadas com caminho e hash. O Planner usa trechos
        relevantes ao gerar novos planos.
      </p>
      <div className="mt-5 flex flex-wrap gap-2">
        <select
          aria-label="Repositório indexado"
          value={selected}
          onChange={(event) => {
            setSelected(event.target.value);
            void loadSources(event.target.value);
          }}
          className="min-w-56"
        >
          <option value="">Escolha um repositório</option>
          {repositories.map((repo) => (
            <option key={repo.id} value={repo.id}>
              {repo.name}
            </option>
          ))}
        </select>
        <button
          disabled={!selected || loading}
          onClick={() => void loadSources(selected)}
          className="rounded-lg border border-[#303642] px-3 py-2 text-sm disabled:opacity-50"
        >
          Atualizar lista
        </button>
      </div>
      {error && (
        <p role="alert" className="mt-4 text-sm text-amber-300">
          {error}
        </p>
      )}
      {selected && (
        <p className="mt-5 text-sm text-slate-400">
          {loading ? "Carregando…" : `${sources.length} fontes indexadas`}
        </p>
      )}
      <div className="mt-4 space-y-2">
        {sources.map((source) => (
          <details
            key={source.id}
            className="rounded-lg border border-[#303642] p-3"
          >
            <summary className="cursor-pointer break-all text-sm">
              {source.path}{" "}
              <span className="text-xs text-slate-500">
                · {source.language}
              </span>
            </summary>
            <p className="mt-2 break-all text-xs text-slate-500">
              SHA-256 {source.sha256} ·{" "}
              {new Date(source.indexed_at).toLocaleString("pt-BR")}
            </p>
            <pre className="mt-3 max-h-72 overflow-auto whitespace-pre-wrap break-all rounded-lg bg-[#0e1118] p-3 text-xs text-slate-300">
              {source.excerpt}
            </pre>
          </details>
        ))}
      </div>
    </section>
  );
}
