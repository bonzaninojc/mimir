"use client";
import { useCallback, useEffect, useState } from "react";
import {
  Activity,
  ArrowRight,
  BookOpen,
  Boxes,
  BrainCircuit,
  CheckCircle2,
  ChevronRight,
  Circle,
  Clock3,
  Cpu,
  FolderGit2,
  GitBranch,
  History,
  LayoutDashboard,
  Loader2,
  Plus,
  RefreshCw,
  Settings,
  ShieldCheck,
  Workflow,
  X,
} from "lucide-react";
import SettingsPanel from "@/components/SettingsPanel";
import BoardsPanel from "@/components/BoardsPanel";
import AgentsPanel from "@/components/AgentsPanel";
import PipelinePanel from "@/components/PipelinePanel";
import RepositoryMemoryPanel from "@/components/RepositoryMemoryPanel";
import MemoryPanel from "@/components/MemoryPanel";
import QualityPanel from "@/components/QualityPanel";
import {
  api,
  type Project,
  type Repository,
  type Audit,
  type Health,
  type WorkItem,
} from "@/lib/api";

type View =
  | "dashboard"
  | "projects"
  | "history"
  | "settings"
  | "boards"
  | "planner"
  | "agents"
  | "memory"
  | "quality";
const nav = [
  { id: "dashboard", label: "Visão geral", icon: LayoutDashboard },
  { id: "boards", label: "Azure Boards", icon: Boxes },
  { id: "projects", label: "Projetos", icon: FolderGit2 },
  { id: "planner", label: "Esteira", icon: Workflow },
  { id: "agents", label: "Agentes", icon: Cpu },
  { id: "memory", label: "Memória", icon: BrainCircuit },
  { id: "quality", label: "Qualidade", icon: ShieldCheck },
  { id: "history", label: "Histórico", icon: History },
  { id: "settings", label: "Configuração", icon: Settings },
] as const;
const box = "rounded-xl border border-[#252b35] bg-[#12161e]";
const primary =
  "inline-flex items-center justify-center gap-2 rounded-lg bg-lime-300 px-4 py-2.5 text-sm font-semibold text-[#18200a] hover:bg-lime-200 disabled:opacity-50";

export default function Home() {
  const [view, setView] = useState<View>("dashboard");
  const [projects, setProjects] = useState<Project[]>([]);
  const [audit, setAudit] = useState<Audit[]>([]);
  const [cards, setCards] = useState<WorkItem[]>([]);
  const [agentCount, setAgentCount] = useState<number | null>(null);
  const [focusCardId, setFocusCardId] = useState<string | undefined>();
  const [health, setHealth] = useState<Health | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [modal, setModal] = useState(false);
  const [busy, setBusy] = useState(false);
  const [formError, setFormError] = useState("");
  const [selected, setSelected] = useState<Project | null>(null);
  const [repositories, setRepositories] = useState<Repository[]>([]);
  const [repoError, setRepoError] = useState("");
  const refresh = useCallback(async (signal?: AbortSignal) => {
    const [status, items, events, assigned, agents] = await Promise.allSettled([
      fetch("/api/backend/health/ready", { cache: "no-store", signal }).then(
        (r) => r.json(),
      ),
      api<Project[]>("api/v1/projects", { signal }),
      api<Audit[]>("api/v1/audit", { signal }),
      api<WorkItem[]>("api/v1/cards", { signal }),
      api<{ id: string }[]>("api/v1/agents", { signal }),
    ]);
    if (signal?.aborted) return;
    if (status.status === "fulfilled" && status.value.checks)
      setHealth(status.value);
    else setHealth(null);
    if (items.status === "fulfilled") {
      setProjects(items.value);
      setError("");
    } else
      setError(
        items.reason instanceof Error
          ? items.reason.message
          : "Não foi possível carregar os projetos",
      );
    if (events.status === "fulfilled") setAudit(events.value);
    if (assigned.status === "fulfilled") setCards(assigned.value);
    if (agents.status === "fulfilled") setAgentCount(agents.value.length);
    setLoading(false);
  }, []);
  useEffect(() => {
    const controller = new AbortController();
    void refresh(controller.signal);
    const interval = setInterval(() => {
      void refresh(controller.signal);
    }, 10000);
    return () => {
      controller.abort();
      clearInterval(interval);
    };
  }, [refresh]);
  useEffect(() => {
    if (!selected) return;
    const controller = new AbortController();
    setRepositories([]);
    setRepoError("");
    api<Repository[]>(`api/v1/projects/${selected.id}/repositories`, {
      signal: controller.signal,
    })
      .then(setRepositories)
      .catch((e) => {
        if (!controller.signal.aborted) setRepoError(e.message);
      });
    return () => controller.abort();
  }, [selected]);
  async function createProject(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setFormError("");
    const data = new FormData(event.currentTarget);
    try {
      await api("api/v1/projects", {
        method: "POST",
        body: JSON.stringify({
          name: data.get("name"),
          description: data.get("description"),
        }),
      });
      setModal(false);
      await refresh();
    } catch (e) {
      setFormError(e instanceof Error ? e.message : "Erro ao salvar");
    } finally {
      setBusy(false);
    }
  }
  async function createRepository(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selected) return;
    setBusy(true);
    setRepoError("");
    const form = event.currentTarget;
    const data = new FormData(form);
    try {
      await api(`api/v1/projects/${selected.id}/repositories`, {
        method: "POST",
        body: JSON.stringify(Object.fromEntries(data)),
      });
      setRepositories(
        await api<Repository[]>(`api/v1/projects/${selected.id}/repositories`),
      );
      form.reset();
      await refresh();
    } catch (e) {
      setRepoError(e instanceof Error ? e.message : "Erro ao salvar");
    } finally {
      setBusy(false);
    }
  }
  const active = nav.find((n) => n.id === view)!;
  return (
    <div className="min-h-screen md:flex">
      <aside className="border-b border-[#252b35] bg-[#10131a] md:fixed md:inset-y-0 md:w-60 md:border-r md:border-b-0">
        <div className="flex items-center gap-3 px-6 py-7">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-lime-300 text-black">
            <BrainCircuit size={22} />
          </div>
          <span className="text-2xl font-bold tracking-tight">
            mimir<span className="text-lime-300">.</span>
          </span>
        </div>
        <div className="px-6 pb-3 text-[10px] font-semibold tracking-[.18em] text-slate-500">
          WORKSPACE LOCAL
        </div>
        <nav
          aria-label="Navegação principal"
          className="flex gap-1 overflow-x-auto px-3 md:flex-col"
        >
          {nav.map((n) => (
            <button
              key={n.id}
              onClick={() => setView(n.id)}
              aria-current={view === n.id ? "page" : undefined}
              className={`flex shrink-0 items-center gap-3 rounded-lg px-3 py-3 text-left text-sm ${view === n.id ? "bg-lime-300/10 text-lime-300" : "text-slate-400 hover:bg-white/5 hover:text-white"}`}
            >
              <n.icon size={17} />
              {n.label}
              {view === n.id && (
                <span className="ml-auto h-1.5 w-1.5 rounded-full bg-lime-300" />
              )}
            </button>
          ))}
        </nav>
        <div className="hidden md:absolute md:bottom-5 md:block md:px-5">
          <div className={`${box} p-3`}>
            <div className="flex items-center gap-2 text-xs text-slate-300">
              <Circle size={7} className="fill-lime-300 text-lime-300" />
              Local-first por design
            </div>
            <p className="mt-2 text-[11px] text-slate-500">
              Seus dados. Sua infraestrutura.
            </p>
          </div>
          <p className="mt-4 text-xs text-slate-600">Mimir · Esteira ao vivo</p>
        </div>
      </aside>
      <div className="min-w-0 flex-1 md:ml-60">
        <header className="flex h-18 items-center justify-between border-b border-[#252b35] px-6 lg:px-10">
          <div className="flex items-center gap-2 text-xs text-slate-500">
            Workspace <ChevronRight size={13} />
            <span className="text-slate-200">{active.label}</span>
          </div>
          <div className="flex items-center gap-3">
            <span className="rounded-md border border-[#303642] px-2 py-1 text-[10px] tracking-wide text-slate-400">
              LOCAL
            </span>
            <div className="flex h-8 w-8 items-center justify-center rounded-full bg-[#242c37] text-xs text-slate-300">
              M
            </div>
          </div>
        </header>
        <main className="mx-auto max-w-7xl p-6 lg:p-10">
          <div className="mb-8 flex flex-wrap items-start justify-between gap-4">
            <div>
              <p className="mb-2 text-xs font-medium uppercase tracking-[.15em] text-lime-300">
                Development orchestrator
              </p>
              <h1 className="text-3xl font-semibold tracking-tight">
                {view === "dashboard"
                  ? "Seu desenvolvimento, em perspectiva."
                  : active.label}
              </h1>
              <p className="mt-3 text-sm text-slate-400">
                {view === "dashboard"
                  ? "Cards, agentes e decisões em uma esteira rastreável."
                  : "Infraestrutura local, estado persistente e decisões rastreáveis."}
              </p>
            </div>
            <button
              className="flex items-center gap-2 rounded-lg border border-[#303642] px-3 py-2 text-xs text-slate-300 hover:bg-white/5"
              onClick={() => void refresh()}
            >
              <RefreshCw size={14} />
              Atualizar
            </button>
          </div>
          {error && (
            <div
              role="alert"
              className="mb-6 rounded-lg border border-amber-500/25 bg-amber-500/5 p-4 text-sm text-amber-200"
            >
              {error}
            </div>
          )}
          {view === "dashboard" && (
            <>
              <div className="mb-6 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
                {[
                  {
                    label: "Projetos recentes",
                    value: loading
                      ? "—"
                      : error
                        ? "—"
                        : String(projects.length),
                    icon: FolderGit2,
                    detail: "Persistidos no PostgreSQL",
                  },
                  {
                    label: "Infraestrutura",
                    value: health?.status === "ok" ? "Disponível" : "Verificar",
                    icon: Activity,
                    detail: "Banco, Redis e worker",
                  },
                  {
                    label: "Eventos de auditoria",
                    value: error ? "—" : String(audit.length),
                    icon: History,
                    detail: "Últimos 100 eventos",
                  },
                  {
                    label: "Agentes",
                    value: agentCount === null ? "—" : String(agentCount),
                    icon: Cpu,
                    detail: "Instruções configuráveis",
                  },
                ].map((card) => (
                  <div key={card.label} className={`${box} p-5`}>
                    <div className="flex items-center justify-between text-xs text-slate-400">
                      {card.label}
                      <card.icon size={16} className="text-slate-500" />
                    </div>
                    <div className="mt-5 text-2xl font-semibold">
                      {card.value}
                    </div>
                    <p className="mt-2 text-[11px] text-slate-500">
                      {card.detail}
                    </p>
                  </div>
                ))}
              </div>
              <div className="grid gap-6 xl:grid-cols-[1.65fr_1fr]">
                <section className={`${box} grid-bg p-7`}>
                  <div className="mb-6 inline-flex items-center gap-2 rounded-full border border-lime-300/20 bg-lime-300/5 px-3 py-1 text-[11px] text-lime-300">
                    <CheckCircle2 size={12} />
                    Fluxo de trabalho · Ativo
                  </div>
                  <h2 className="max-w-md text-2xl font-semibold leading-snug">
                    Do card ao plano,
                    <br />
                    cada passo à vista.
                  </h2>
                  <p className="mt-4 max-w-lg text-sm leading-relaxed text-slate-400">
                    Cadastre seu projeto, conecte o Azure Boards e acompanhe o
                    refinamento e o planejamento na esteira. As etapas futuras
                    só avançam com execução e evidências reais.
                  </p>
                  <div className="my-7 flex items-center gap-3 text-slate-600">
                    <FolderGit2 size={26} />
                    <span className="h-px w-12 bg-[#303642]" />
                    <Workflow size={26} />
                    <span className="h-px w-12 bg-[#303642]" />
                    <ShieldCheck size={26} />
                  </div>
                  <button
                    className={primary}
                    onClick={() => {
                      setFormError("");
                      setModal(true);
                    }}
                  >
                    <Plus size={16} />
                    Cadastrar projeto
                    <ArrowRight size={15} />
                  </button>
                </section>
                <section className={`${box} p-6`}>
                  <h2 className="mb-1 font-medium">Saúde da infraestrutura</h2>
                  <p className="mb-6 text-xs text-slate-500">
                    Verificação real a cada 10 segundos
                  </p>
                  {["database", "redis", "worker"].map((key) => (
                    <div
                      key={key}
                      className="flex items-center justify-between border-b border-[#252b35] py-4 last:border-0"
                    >
                      <div className="flex items-center gap-3 text-sm">
                        <div className="rounded-lg bg-[#1c222d] p-2">
                          <Activity size={15} className="text-slate-500" />
                        </div>
                        {
                          (
                            {
                              database: "PostgreSQL + pgvector",
                              redis: "Redis",
                              worker: "Worker Python",
                            } as Record<string, string>
                          )[key]
                        }
                      </div>
                      <span
                        className={`text-xs ${health?.checks[key] === "ok" ? "text-lime-300" : "text-amber-300"}`}
                      >
                        {health?.checks[key] === "ok"
                          ? "Disponível"
                          : "Indisponível"}
                      </span>
                    </div>
                  ))}
                </section>
              </div>
              <section className={`${box} mt-6 p-6`}>
                <div className="mb-5 flex items-center justify-between">
                  <h2 className="font-medium">Projetos recentes</h2>
                  <button
                    className="flex items-center gap-1 text-xs text-lime-300"
                    onClick={() => setView("projects")}
                  >
                    Ver projetos
                    <ArrowRight size={13} />
                  </button>
                </div>
                {projects.length ? (
                  projects.slice(0, 3).map((project) => (
                    <button
                      key={project.id}
                      onClick={() => {
                        setSelected(project);
                        setView("projects");
                      }}
                      className="flex w-full items-center gap-4 border-t border-[#252b35] py-4 text-left"
                    >
                      <FolderGit2 size={19} className="text-slate-500" />
                      <div className="flex-1">
                        <div className="text-sm">{project.name}</div>
                        <p className="mt-1 line-clamp-1 text-xs text-slate-500">
                          {project.description || "Sem descrição"}
                        </p>
                      </div>
                      <ChevronRight size={16} className="text-slate-500" />
                    </button>
                  ))
                ) : (
                  <div className="flex items-center gap-3 py-5 text-sm text-slate-500">
                    <FolderGit2 size={20} />
                    {error
                      ? "Projetos indisponíveis enquanto a API estiver desconectada."
                      : "Nenhum projeto cadastrado. Adicione o primeiro para começar."}
                  </div>
                )}
              </section>
            </>
          )}
          {view === "projects" && (
            <div className="grid gap-6 lg:grid-cols-2">
              <section className={`${box} p-6`}>
                <div className="mb-6 flex items-center justify-between">
                  <h2 className="font-medium">Seus projetos</h2>
                  <button
                    className={primary}
                    onClick={() => {
                      setFormError("");
                      setModal(true);
                    }}
                  >
                    <Plus size={14} />
                    Novo projeto
                  </button>
                </div>
                {projects.map((p) => (
                  <button
                    key={p.id}
                    className={`mb-2 flex w-full items-center gap-3 rounded-lg border p-4 text-left ${selected?.id === p.id ? "border-lime-300/40 bg-lime-300/5" : "border-[#252b35]"}`}
                    onClick={() => setSelected(p)}
                  >
                    <FolderGit2 size={18} />
                    <div>
                      <span className="text-sm">{p.name}</span>
                      <p className="mt-1 text-xs text-slate-500">
                        {p.description}
                      </p>
                    </div>
                  </button>
                ))}
                {!projects.length && (
                  <p className="text-sm text-slate-500">
                    Nenhum projeto disponível.
                  </p>
                )}
              </section>
              <section className={`${box} p-6`}>
                {selected ? (
                  <>
                    <h2 className="font-medium">
                      Repositórios · {selected.name}
                    </h2>
                    <p className="mt-2 mb-5 text-xs text-slate-500">
                      Associe um checkout local para indexar o código. O clone
                      automático entra em fase futura.
                    </p>
                    {repositories.map((repo) => (
                      <div
                        key={repo.id}
                        className="mb-3 rounded-lg border border-[#252b35] p-4"
                      >
                        <div className="flex items-center gap-2 text-sm">
                          <GitBranch size={15} />
                          {repo.name}
                        </div>
                        <p className="mt-2 break-all text-xs text-slate-500">
                          {repo.url} · {repo.default_branch}
                        </p>
                        <RepositoryMemoryPanel
                          repository={repo}
                          onMapped={(mapped) =>
                            setRepositories((rows) =>
                              rows.map((row) =>
                                row.id === mapped.id ? mapped : row,
                              ),
                            )
                          }
                        />
                      </div>
                    ))}
                    <form
                      onSubmit={createRepository}
                      className="mt-6 space-y-4"
                    >
                      <div>
                        <label htmlFor="repo-name">Nome do repositório</label>
                        <input
                          id="repo-name"
                          name="name"
                          required
                          maxLength={120}
                        />
                      </div>
                      <div>
                        <label htmlFor="repo-url">
                          URL HTTPS (sem credenciais)
                        </label>
                        <input
                          id="repo-url"
                          name="url"
                          type="url"
                          required
                          placeholder="https://dev.azure.com/org/projeto/_git/repo"
                        />
                      </div>
                      <div>
                        <label htmlFor="repo-branch">Branch padrão</label>
                        <input
                          id="repo-branch"
                          name="default_branch"
                          defaultValue="main"
                          required
                        />
                      </div>
                      {repoError && (
                        <p role="alert" className="text-sm text-amber-300">
                          {repoError}
                        </p>
                      )}
                      <button disabled={busy} className={primary}>
                        Associar repositório
                      </button>
                    </form>
                  </>
                ) : (
                  <div className="py-16 text-center text-sm text-slate-500">
                    Selecione um projeto para associar repositórios.
                  </div>
                )}
              </section>
            </div>
          )}
          {view === "history" && (
            <section className={`${box} p-6`}>
              <h2 className="mb-2 font-medium">Auditoria da fundação</h2>
              <p className="mb-6 text-xs text-slate-500">
                Eventos reais de cadastro. Replay de execuções será implementado
                na Fase 9.
              </p>
              {audit.map((e) => (
                <div
                  key={e.id}
                  className="flex items-start gap-4 border-t border-[#252b35] py-4"
                >
                  <Clock3 size={16} className="mt-1 text-lime-300" />
                  <div>
                    <p className="text-sm">{e.kind}</p>
                    <p className="mt-2 text-xs text-slate-500">
                      {new Date(e.created_at).toLocaleString("pt-BR")} ·{" "}
                      {e.entity_id}
                    </p>
                  </div>
                </div>
              ))}
              {!audit.length && (
                <p className="text-sm text-slate-500">
                  Nenhum evento disponível.
                </p>
              )}
            </section>
          )}
          {view === "boards" && (
            <BoardsPanel
              openSettings={() => setView("settings")}
              focusCardId={focusCardId}
            />
          )}
          {view === "planner" && (
            <PipelinePanel
              openCard={(id) => {
                setFocusCardId(id);
                setView("boards");
              }}
            />
          )}
          {view === "agents" && <AgentsPanel />}
          {view === "memory" && <MemoryPanel projects={projects} />}
          {view === "quality" && (
            <QualityPanel openPipeline={() => setView("planner")} />
          )}
          {view === "settings" && <SettingsPanel />}
          <footer className="mt-10 flex items-center justify-between border-t border-[#252b35] pt-5 text-[11px] text-slate-600">
            <span>MIMIR / LOCAL DEVELOPMENT PLATFORM</span>
            <span className="flex items-center gap-1.5">
              <BookOpen size={12} />
              Esteira ao vivo
            </span>
          </footer>
        </main>
      </div>
      {modal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-5">
          <section
            role="dialog"
            aria-modal="true"
            aria-labelledby="project-modal-title"
            className={`${box} w-full max-w-lg p-6`}
          >
            <div className="mb-6 flex items-center justify-between">
              <h2 id="project-modal-title" className="text-xl font-medium">
                Novo projeto
              </h2>
              <button aria-label="Fechar" onClick={() => setModal(false)}>
                <X size={18} />
              </button>
            </div>
            <form onSubmit={createProject} className="space-y-4">
              <div>
                <label htmlFor="project-name">Nome do projeto</label>
                <input
                  autoFocus
                  id="project-name"
                  name="name"
                  required
                  maxLength={120}
                />
              </div>
              <div>
                <label htmlFor="project-description">Descrição</label>
                <textarea
                  id="project-description"
                  name="description"
                  rows={3}
                  maxLength={10000}
                />
              </div>
              {formError && (
                <p role="alert" className="text-sm text-amber-300">
                  {formError}
                </p>
              )}
              <button disabled={busy} className={`${primary} w-full`}>
                {busy ? (
                  <Loader2 size={16} className="animate-spin" />
                ) : (
                  <Plus size={16} />
                )}
                Salvar projeto
              </button>
            </form>
          </section>
        </div>
      )}
    </div>
  );
}
