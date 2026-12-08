# Arquitetura

## Fundação (Fase 1)
Monorepo com frontend Next.js/React/TypeScript/Tailwind, API FastAPI/Pydantic, SQLAlchemy assíncrono, PostgreSQL 16 com pgvector, Redis 7 e worker Python independente. Docker Compose publica somente frontend e API no loopback. Banco e Redis permanecem na rede interna.

Frontend consome um proxy same-origin que mantém o token local no servidor. Contratos TypeScript são gerados do OpenAPI. API fornece CRUD inicial de projetos/repositórios e auditoria persistente. Liveness mede o processo; readiness verifica banco, revisão da migration, extensão vector, Redis e heartbeat do worker. Falha real retorna 503. Worker atualiza heartbeat com TTL, recebe SIGTERM e libera conexões. Não executa agentes na Fase 1.

## Módulos e interfaces
- Core: serviço de projetos agora; ExecutionService e StateMachine na Fase 4.
- Connect: protocolo WorkItemConnector, sync idempotente por conexão/ID/revisão (Fase 2).
- Brain: RefinementService e PlannerService com saídas Pydantic (Fases 3–4).
- Agents: protocolo ModelProvider; OllamaProvider central, fila e semáforo (Fase 2).
- Memory: RepositoryIndexer e ContextRetriever com fontes versionadas (Fase 5).
- Guard: GateRunner e ReviewService, resultados/evidências objetivos (Fase 7).
- Recovery: RecoveryService com orçamento, fingerprint de falhas e snapshots (Fase 8).
- History: auditoria inicial; EventStore, replay somente leitura e comparação (Fase 9).

Somente módulos explicitamente implementados têm endpoints. Protocolos não implicam implementação funcional. Estado durável fica no PostgreSQL; Redis serve coordenação temporária, nunca fonte exclusiva de verdade. Execuções futuras terão checkpoints, claim com lease, idempotência e reconciliador após reinício. Sequencial no MVP; paralelismo futuro com dependências e locks de arquivos.

## Referências
[Next.js App Router](https://nextjs.org/docs/app/getting-started/installation), [FastAPI lifespan](https://fastapi.tiangolo.com/advanced/events/), [SQLAlchemy async](https://docs.sqlalchemy.org/en/20/orm/extensions/asyncio.html).

## Integrações implementadas após a fundação

`integration_api.py` expõe configuração protegida, cards e propostas de plano. `integrations.py` concentra clientes Azure, Ollama e Telegram. `workflows.py` persiste sincronização e outbox; o worker consulta Azure opcionalmente e entrega notificações. Credenciais são cifradas na camada de aplicação por Fernet com chave externa ao banco. A origem Azure é única nesta etapa; o projeto local associado restringe o contexto de repositórios usado no plano. Não há execução de código nem revisão automática nesta camada.

## Validação e entrega implementadas

`validation_snapshot.py` cria diff Git e snapshots limitados do checkout somente para leitura. A API grava um job tipado no volume privado. `gate_runner.py` é um serviço sem rede e sem credenciais que copia o snapshot para `/tmp`, executa build/lint/testes com UID separado e escreve resultados atômicos. O worker importa as evidências para PostgreSQL, executa uma chamada Ollama do Reviewer Agent com sessão/prompt próprios e move a execução para correção, falha ou aprovação humana. A API só aceita conclusão quando a tentativa atual tem todos os gates aprovados, parecer favorável e hash do diff íntegro. A correção nesta etapa é manual no checkout, no máximo três tentativas. Não há modificação automática do código nem entrega externa.
