# Fase 1 — Fundação implementada

## Funcionalidades

- Monorepo Git inicializado, sem commits nem publicação remota.
- API FastAPI, configuração Pydantic/SecretStr, SQLAlchemy assíncrono e OpenAPI.
- Projetos e referências de repositórios persistentes; constraints de unicidade, FKs, índices e migrations Alembic.
- Auditoria atômica com cada cadastro, sem descrição/URL/segredos no payload.
- PostgreSQL 16 com pgvector, Redis 7 persistente e worker com heartbeat/TTL e encerramento por sinais.
- Liveness separado de readiness (PostgreSQL, revisão Alembic, extensão vector, Redis, worker). Dependência indisponível retorna 503 com mensagem sanitizada.
- Frontend Next.js/React/TypeScript/Tailwind: dashboard, projetos/repositórios, histórico e configuração informativa. Módulos futuros mostram roadmap explicitamente.
- Proxy same-origin com allowlist, segredo somente no servidor, limite de payload e origens confiáveis para mutações.
- Docker Compose com migrations antes dos serviços, volumes e portas no loopback; profile de testes com banco temporário separado.
- Lockfiles, geração de contratos, pytest, Ruff, Vitest, Playwright, Prettier e workflow GitHub Actions.

## Arquivos relevantes

`backend/src/mimir/main.py`, `models.py`, `schemas.py`, `config.py`, `health.py`, `worker.py`, `contracts.py`; `backend/migrations/versions/0001_foundation.py`; `frontend/src/app/page.tsx`; `frontend/src/app/api/backend/[...path]/route.ts`; `frontend/src/lib/api-types.ts`; `packages/contracts/openapi.json`; `compose.yaml`; `README.md`; `.github/workflows/checks.yml`.

## Decisões

Implementação limitada à fundação exigida, com cadastro real em vez de cards ou agentes fictícios. As demais tabelas entrarão com os módulos funcionais correspondentes. Redis não substitui o PostgreSQL como fonte de estado durável. O worker desta fase não consome fila nem executa agentes. Tipos frontend são derivados de OpenAPI. Modelos/credenciais Ollama/Azure não foram hardcoded nem requeridos prematuramente.

Frontend usa componentes Tailwind próprios, sem shadcn/ui nesta etapa. Build/dev usam webpack para compatibilidade com o ambiente local. Atualização do Vitest eliminou os avisos encontrados na instalação inicial. Dependências Python de runtime foram fixadas a partir da imagem Linux validada; dev também possui lockfile.

## Verificação realizada

- pytest local: **11 passed, 1 skipped** (PostgreSQL não exposto no host).
- pytest no profile Docker, Python 3.12, banco separado: **12 passed**, incluindo migrations Alembic e operação vetorial real.
- Ruff: passou.
- Vitest: **7 passed** (dados reais via contrato, cadastro, roadmap, allowlist, origem/CSRF e falhas sanitizadas).
- TypeScript: passou.
- Prettier: passou.
- Build Next.js de produção: passou localmente e na imagem Docker.
- Playwright: **2 passed**, incluindo cadastro de projeto/repositório, reload e auditoria contra PostgreSQL real. Teste de navegação usa mocks explícitos.
- Docker Compose: configuração válida; API/frontend/PostgreSQL/Redis/worker saudáveis, migration terminou com código zero e readiness retornou todos os checks `ok`.
- Layout inspecionado em 1440px e 390px: sem overflow horizontal da página.
- npm audit: **0 vulnerabilidades** no momento da validação.

O teste ponta a ponta deixou um projeto E2E com repositório no banco da aplicação como evidência. Nenhum card/execução/agente foi inventado. Banco temporário de testes foi encerrado. Workflow CI foi criado, mas não executado em serviço remoto.

## Limitações e próximos passos

Ainda não há Azure DevOps, OllamaProvider, filas de jobs, agentes, indexação, embeddings armazenados, máquina de estados, execução de código, gates, reviewer, recovery ou replay. Dashboard atualiza saúde/cadastros por polling; streaming de execuções entra quando existirem execuções reais. Cadastro de repositório apenas salva a referência. Sem login multiusuário/RBAC/TLS; instalação deve permanecer local. Listas limitadas a 100, ainda sem paginação. Credenciais Azure serão integradas com secret store na Fase 2, não no banco em texto puro.

**Próxima fase recomendada: Fase 2 — Integrações.** Implementar OllamaProvider central com descoberta/capacidades/concorrência/timeout/schema e cliente Azure DevOps com credenciais protegidas, sync idempotente, filtros, revisões e tratamento de falhas. Validar com mocks em testes e configuração real documentada.

As fases posteriores estão registradas em `IMPLEMENTATION_PHASE2.md` até `IMPLEMENTATION_PHASE6.md`. O estado atual da esteira ao vivo e Robot Framework está em `IMPLEMENTATION_PHASE6.md`.
