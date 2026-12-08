# Mimir

**Esteira local de desenvolvimento assistido por IA: do card do Azure Boards ao diff validado, com gates isolados, revisão por agente e aprovação humana.**

O Mimir pega um card, refina o requisito e propõe um plano estruturado com agentes locais (Ollama), buscando contexto no código do repositório. Depois valida a alteração em um **runner isolado sem rede** (build, lint, testes e Robot Framework), aciona um **agente revisor independente** e só conclui com aprovação humana. Cada decisão e evidência fica registrada e pode ser consultada.

![Python](https://img.shields.io/badge/Python-FastAPI%20%C2%B7%20SQLAlchemy-3776AB?logo=python&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js-TypeScript-000000?logo=nextdotjs)
![Ollama](https://img.shields.io/badge/Agentes-Ollama%20local-000000)
![Postgres](https://img.shields.io/badge/PostgreSQL-pgvector-4169E1?logo=postgresql&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)
![CI](https://img.shields.io/badge/CI-GitHub%20Actions-2088FF?logo=githubactions&logoColor=white)

---

## O problema

Assistentes de código geram diffs rápido, mas a pergunta que importa num time é outra: **esse diff pode entrar?** O Mimir trata a IA como mais um participante da esteira, sujeito às mesmas regras que um desenvolvedor: o plano é aprovado, o código passa por gates objetivos, outro revisor analisa o resultado e uma pessoa decide.

## Fluxo

```mermaid
stateDiagram-v2
  direction LR
  [*] --> Card: sync Azure Boards
  Card --> Refinamento: Refinement Agent
  Refinamento --> Plano: Planner Agent + memória de código
  Plano --> PREPARED: aprovação humana
  PREPARED --> VALIDATING: diff vs HEAD + snapshot
  VALIDATING --> REVIEWING: gates ok
  VALIDATING --> RECOVERY: gate falhou
  REVIEWING --> AWAITING_APPROVAL: parecer favorável
  REVIEWING --> RECOVERY: achados críticos
  RECOVERY --> VALIDATING: correção (máx. 3)
  RECOVERY --> FAILED: orçamento esgotado
  AWAITING_APPROVAL --> COMPLETED: aprovação humana
```

## Destaques técnicos

| Área | Implementação |
| --- | --- |
| **Agentes** | Refinement, Planner e Reviewer com saída JSON validada por Pydantic. Instruções, modelo e estado de cada agente são editáveis na interface. O plano é validado como DAG. |
| **Memória de código** | Indexação seletiva do checkout com trechos identificados por caminho e hash, entregues ao Planner como contexto. |
| **Revisão independente** | O Reviewer roda em sessão própria e recebe diff, requisitos e evidências dos gates. Achados críticos ou maiores **bloqueiam** a aprovação, mesmo que o modelo responda `approve`. |
| **Gate runner isolado** | Contêiner sem rede, sem credenciais e sem Docker socket, com filesystem somente leitura, UID sem privilégios e limites de CPU, memória, pids e 180 s por gate. Diffs com padrões de segredo são recusados e os logs são redigidos. |
| **Controle da execução** | Pausar, retomar e cancelar o grupo de processos do gate. Resultados atrasados de jobs cancelados são descartados. |
| **Integrações** | Azure Boards (sync idempotente por revisão), Telegram via outbox com deduplicação e reenvio. Tokens cifrados com Fernet antes de persistir. |
| **Engenharia de base** | Migrations Alembic versionadas, contratos TypeScript gerados do OpenAPI, readiness que verifica banco, pgvector, Redis e heartbeat do worker, e CI no GitHub Actions. |

## Segurança por design

Conteúdo de cards, código e documentos é tratado como **não confiável** (prompt injection). Por isso:

- nenhum agente executa comando sugerido pelo modelo; o runner só roda comandos fixos por ecossistema;
- o frontend nunca recebe tokens, porque um proxy same-origin com allowlist mantém o token da API no servidor;
- tudo é publicado apenas em `127.0.0.1`, e banco e Redis ficam na rede interna;
- merge, deploy e ações destrutivas exigem aprovação humana persistida.

Detalhes em [`docs/SECURITY.md`](docs/SECURITY.md).

## Verificação

- **Backend:** 40 testes pytest, Ruff e formatação
- **Frontend:** typecheck, 12 testes Vitest, build de produção e 5 testes E2E com Playwright
- **Integração:** stack Docker reconstruída, migrations aplicadas e pausa, retomada e cancelamento exercitados contra processo real no runner

## Rodar

Requisitos: Docker Compose v2 e portas 3000/8000 livres. Ollama, Azure DevOps e Telegram são configurados pela interface.

```sh
cp .env.example .env        # preencha POSTGRES_PASSWORD, MIMIR_API_TOKEN e MIMIR_ENCRYPTION_KEY
docker compose up --build -d
```

- Interface: http://localhost:3000
- API (OpenAPI): http://localhost:8000/docs

O primeiro fluxo completo, a configuração do Telegram, os gates por ecossistema e a solução de problemas estão em [`docs/GUIA.md`](docs/GUIA.md). Há também um resumo executivo em [`output/pdf/mimir-visao-executiva.pdf`](output/pdf/mimir-visao-executiva.pdf).

## Estado atual e próximos passos

**Hoje o Mimir planeja, valida e revisa. Ele ainda não escreve código sozinho.** As alterações são feitas por uma pessoa ou por uma ferramenta externa, e o Mimir decide se estão prontas.

Próximos marcos ([roadmap](docs/ROADMAP.md)):

1. Agente de desenvolvimento em worktree isolada, com ferramentas tipadas de edição e checkpoints
2. Recuperação automática controlada, com orçamento de tentativas e de tempo
3. Entrega após aprovação: branch, commit, pull request e atualização do card
4. Memória híbrida com busca vetorial (pgvector) e replay de execuções

A evolução fase a fase, com o que foi entregue e os limites de cada uma, está em [`docs/IMPLEMENTATION.md`](docs/IMPLEMENTATION.md).

## Stack

Python 3.12 · FastAPI · Pydantic · SQLAlchemy async · Alembic · PostgreSQL 16 + pgvector · Redis 7 · Next.js (App Router) · TypeScript · Tailwind · Ollama · Robot Framework · Docker Compose · Playwright · Vitest · GitHub Actions

---

<details>
<summary><b>English summary</b></summary>

**Mimir** is a local, AI-assisted delivery pipeline that takes an Azure Boards card to a validated diff. Local agents (Ollama) refine the requirement and produce a structured, DAG-validated plan grounded in indexed repository code. Changes are validated in a network-less, credential-less, unprivileged gate-runner container (build, lint, tests, Robot Framework), then reviewed by an independent Reviewer agent whose critical findings block approval regardless of the model's verdict. Completion always requires human approval. All untrusted content is treated as potential prompt injection, secrets are Fernet-encrypted, and every decision and piece of evidence is persisted and auditable.
</details>

**Autor:** Julio Cesar Bonzanino
