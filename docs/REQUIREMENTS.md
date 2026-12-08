# Requisitos e escopo

Objetivo final: consultar cards Azure atribuídos ao usuário, refinar, planejar, executar em worktree/container, validar, revisar, recuperar falhas e apresentar entrega para aprovação, usando exclusivamente Ollama local.

## Fase 1 entregue nesta etapa
- Monorepo, API/backend/frontend separados, configuração validada.
- PostgreSQL/pgvector, Redis, worker, migrations, health checks.
- Cadastro persistente de projetos e repositórios, auditoria e interface de operação.
- OpenAPI e contratos TypeScript gerados; testes de API, persistência e interface.
- Compose e instruções de execução/configuração.

## Aceite das fases futuras
2. Ollama (disponibilidade/modelos/chat/stream/schema/tools/embeddings/timeouts/concorrência) e Azure (filtros, relações, comentários, sync idempotente, erros/revisões).
3. Refinamento estruturado separa fatos/hipóteses/recomendações; edição e aprovação explícita antes de subtarefas externas.
4. DAG validado; plano aprovado; pause/cancel/resume/retry, checkpoint e detecção de travamento.
5. Chunking seletivo sem segredos/binários/builds; pgvector+texto; fontes/commit; orçamento e invalidação.
6. Worktrees exclusivos; ferramentas permitidas; execução Docker limitada, sem credenciais/socket/rede automática.
7. Gates obrigatórios e reviewer independente; findings altos/críticos bloqueiam conclusão.
8. Recovery até 3 tentativas/20 minutos; interromper falha repetida; nunca remover testes como correção.
9. Eventos, artefatos, prompts versionados, replay de auditoria e reexecução vinculada.
10. E2E completo com mocks das integrações, métricas e robustez.

A Fase 1 não atende ainda os 16 critérios do MVP final. Cards, agentes, memória, execução e quality gates devem exibir indisponibilidade até implementação real.
