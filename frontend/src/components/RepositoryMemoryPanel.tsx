"use client";

import { useEffect, useState } from "react";
import { api, type Repository } from "@/lib/api";

type MemorySource = {
  id: string;
  path: string;
  language: string;
  sha256: string;
  indexed_at: string;
};
type IndexResult = {
  scanned: number;
  created: number;
  updated: number;
  removed: number;
};

export default function RepositoryMemoryPanel({
  repository,
  onMapped,
}: {
  repository: Repository;
  onMapped: (repository: Repository) => void;
}) {
  const [subpath, setSubpath] = useState(repository.source_subpath);
  const [sources, setSources] = useState<MemorySource[]>([]);
  const [result, setResult] = useState<IndexResult | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    setSubpath(repository.source_subpath);
    setSources([]);
    if (!repository.source_subpath) return;
    void api<MemorySource[]>(`api/v1/repositories/${repository.id}/memory`)
      .then(setSources)
      .catch((e) =>
        setError(e instanceof Error ? e.message : "Erro ao carregar fontes"),
      );
  }, [repository.id, repository.source_subpath]);

  async function mapSource(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setResult(null);
    try {
      const mapped = await api<Repository>(
        `api/v1/repositories/${repository.id}/source`,
        {
          method: "PUT",
          body: JSON.stringify({ subpath }),
        },
      );
      onMapped(mapped);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Erro ao vincular pasta");
    } finally {
      setBusy(false);
    }
  }

  async function indexSource() {
    setBusy(true);
    setError("");
    try {
      const indexed = await api<IndexResult>(
        `api/v1/repositories/${repository.id}/index`,
        {
          method: "POST",
          body: "{}",
        },
      );
      setResult(indexed);
      setSources(
        await api<MemorySource[]>(
          `api/v1/repositories/${repository.id}/memory`,
        ),
      );
    } catch (e) {
      setError(e instanceof Error ? e.message : "Erro ao indexar fontes");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mt-4 border-t border-[#252b35] pt-4">
      <form onSubmit={mapSource} className="flex flex-wrap items-end gap-2">
        <div className="min-w-48 flex-1">
          <label
            htmlFor={`source-${repository.id}`}
            className="text-xs text-slate-400"
          >
            Pasta dentro de repositories/
          </label>
          <input
            id={`source-${repository.id}`}
            value={subpath}
            onChange={(event) => setSubpath(event.target.value)}
            placeholder="meu-repo"
            required
          />
        </div>
        <button
          disabled={busy}
          className="rounded-lg border border-[#303642] px-3 py-2 text-xs"
        >
          Vincular pasta
        </button>
        <button
          type="button"
          disabled={busy || !repository.source_subpath}
          onClick={() => void indexSource()}
          className="rounded-lg bg-lime-300 px-3 py-2 text-xs font-semibold text-black disabled:opacity-50"
        >
          Indexar agora
        </button>
      </form>
      <p className="mt-2 text-xs text-slate-500">
        Coloque o checkout em repositories/ na pasta do Mimir. A API lê essa
        pasta sem permissão de escrita. Trechos selecionados são guardados no
        banco local para o Planner.
      </p>
      {result && (
        <p className="mt-2 text-xs text-lime-300">
          {result.scanned} lidos · {result.created} novos · {result.updated}{" "}
          atualizados · {result.removed} removidos
        </p>
      )}
      {error && (
        <p role="alert" className="mt-2 text-xs text-amber-300">
          {error}
        </p>
      )}
      {repository.source_subpath && (
        <p className="mt-2 text-xs text-slate-400">
          Pasta vinculada: {repository.source_subpath} · {sources.length} fontes
          indexadas
        </p>
      )}
    </div>
  );
}
