# Roadmap

1. ✅ Fundação: docs, monorepo, Compose, PostgreSQL/pgvector, Alembic, Redis, worker, API, interface e testes.
2. ✅ Integrações iniciais: OllamaProvider e AzureDevOpsClient reais, configuração segura, mocks nos testes e limites/retries.
3. Parcial — cards sincronizados com filtros/detalhes e refinamento estruturado editável, aprovável ou rejeitável. Faltam filtros configuráveis por conexão e criação de subtarefas Azure após aprovação.
4. Parcial — Planner com DAG, aprovação e contexto real do checkout; faltam orquestração sequencial e transições de execução.
5. Parcial — indexação seletiva com hash, invalidação e referências; faltam embeddings pgvector e busca híbrida.
6. Parcial — runner sem rede/segredos para validação de snapshot; faltam agentes que alterem código em worktrees e ferramentas de edição controladas.
7. Parcial — build, lint, testes Node/Python e Robot Framework quando há suítes `.robot`, logs ao vivo e Reviewer Agent independente; faltam gates configuráveis por projeto.
8. Parcial — até três correções manuais e revalidações, achados visíveis e aprovação humana final; falta correção automática controlada.
9. Parcial — histórico de eventos por execução e controles de pausa, retomada e cancelamento dos gates; faltam replay de auditoria, reexecução vinculada e comparação.
10. Estabilização: E2E mock de todo o workflow, observabilidade, documentação e limites.

Próximo marco: agentes de desenvolvimento com ferramentas de edição tipadas em worktree isolada, seguidos pelos gates e pela revisão já implementados. A conclusão interna exige evidências e aprovação humana; merge, push e deploy continuam fora do fluxo automático.
