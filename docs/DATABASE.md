# Banco de dados

PostgreSQL é a fonte durável. IDs internos UUID; horários UTC; IDs Azure separados. Alembic aplica migrations versionadas até `0006_validation_delivery`; `0001_foundation` instala pgvector. Índices/constraints versionados.

## Schema inicial
- projects: id UUID, name único (1–120 caracteres), description, created_at.
- repositories: id UUID, project_id FK CASCADE, name, URL HTTPS, default_branch, created_at; unique(project_id, url), índice project_id.
- audit_events: id UUID, kind, entity_id UUID, payload JSON, created_at com índice. Apenas metadata não sensível.

Criação de entidade e auditoria na mesma transação. Sem credenciais neste schema.

## Evolução prevista
Fases 2–3: users, azure_connections (referências a secret store), work_items, work_item_snapshots, agent_definitions, agent_model_configs e approval_requests.
Fases 4–6: execution_plans, plan_tasks, executions, agent_runs, tool_calls, architectural_memories, memory_sources, embeddings (dimensão compatível com modelo), architectural_decisions.
Fases 7–9: quality_gate_definitions/results, review_findings, recovery_attempts, execution_events e execution_artifacts.

Cada tabela deve entrar com o módulo funcional correspondente, relacionamento e migration; não criar tabelas vazias apenas para aparentar completude. Embeddings devem registrar modelo/dimensão/versão e invalidar por fonte. Snapshots Azure têm unicidade conexão+external_id+revision. Eventos terão execução/agente/correlação e payload redigido.

## Operação
`alembic upgrade head` antes de API/worker. `alembic downgrade base` destrói tabelas: somente em ambiente descartável com autorização. Volumes Compose preservam dados; `docker compose down` preserva volumes. Backups: pg_dump/pg_restore conforme procedimento do operador.

## Migration 0002 — integrações

`integration_config` contém uma instalação local (id=1) e credenciais Azure/Telegram cifradas por Fernet; modelos e URLs não sensíveis ficam em colunas normais. `work_items` separa UUID interno de ID Azure; `work_item_snapshots` tem unicidade por item+revisão. `plan_proposals` guarda JSON estruturado e aprovação humana. `notification_outbox` possui chave única de deduplicação, tentativas, próximo envio e confirmação. Auditoria continua em `audit_events`. O banco preserva dados da migration 0001.

## Migration 0003 — projeto local

`integration_config.local_project_id` referencia `projects.id` com `ON DELETE SET NULL`. O planejador consulta apenas repositórios desse projeto.

## Migration 0004 — agentes e refinamento

`agent_definitions` guarda chave estável, nome, instruções, modelo e estado ativo; oito papéis iniciais são criados na migração. `refinement_proposals` guarda JSON estruturado, modelo/agente de origem, edição e decisão humana. A referência ao agente usa `ON DELETE SET NULL` para preservar o refinamento se o agente for removido.

## Migration 0005 — fontes e execução preparada

`repositories.source_subpath` vincula um checkout dentro da pasta local permitida. `memory_sources` guarda caminho relativo, hash SHA-256, linguagem, trecho e data da indexação, com unicidade por repositório/caminho. `executions` guarda o plano aprovado, card, estado, bloqueio e checkpoint; `execution_events` registra a preparação. Os trechos de fonte são texto no banco local e precisam da mesma proteção de backup/acesso que os cards.

## Migration 0006 — gates, revisão e entrega

`executions` recebe contagem de tentativas, diff e SHA-256, parecer/resumo/achados do revisor e aprovação humana. `gate_evidence` guarda build, lint e teste por repositório/tentativa, incluindo status, código de saída, duração e log limitado. `execution_events` e `audit_events` registram transições e decisões. A revisão esperada no health check é `0006_validation_delivery`.
