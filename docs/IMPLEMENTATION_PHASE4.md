# Fase 4 — Contexto local e preparação de execução

## Implementado

- Repositórios podem apontar para uma pasta relativa em `repositories/`, montada somente para leitura na API e no worker. A API valida o caminho e impede escape por `..` ou symlink.
- Indexador local limitado a 500 arquivos e 2 MB. Lê apenas extensões de código/documentação, ignora arquivos ocultos, dependências, binários, lockfiles e conteúdo com padrões de segredo. Persiste caminho, linguagem, SHA-256, trecho e data; reindexação atualiza arquivos alterados e remove fontes ausentes.
- Tela **Projetos** permite vincular e indexar; **Memória** mostra as fontes e trechos armazenados. O Planner recebe até dez trechos ranqueados pelo título do card, com referência ao arquivo e hash.
- Plano aprovado pode criar uma execução persistida e idempotente com checkpoint e evento de auditoria. A esteira mostra o estado `PREPARED` e o bloqueio explícito até existir executor isolado e gates.
- Migração `0005_memory_execution`, contratos OpenAPI atualizados e testes do scanner, da indexação, dos pré-requisitos da execução e da esteira.

## Limites

O índice atual é textual, sem embeddings ou pgvector na recuperação. Os trechos selecionados ficam em texto no PostgreSQL local; proteja backup e acesso ao banco. O filtro de segredos é uma proteção adicional, não um detector completo; escolha checkouts sem arquivos sensíveis. Indexar não clona nem altera o repositório. A preparação não executa comandos, não cria worktree e não passa por gates. A estação Desenvolvimento só indica o plano aprovado e a preparação, com bloqueio visível. Histórico detalhado de execução e replay ainda estão pendentes.

## Verificação

- Backend local: **32 passed, 1 skipped** (teste PostgreSQL reservado ao profile Docker); Ruff e formatação passaram.
- Backend Docker com PostgreSQL descartável: **33 passed**, incluindo migration `0005_memory_execution` e pgvector existente. O banco de teste foi encerrado.
- Frontend: TypeScript, Prettier, build de produção e **10 testes Vitest** passaram.
- Playwright: **5 passed, 1 skipped** (o teste live é opcional). Um teste cobre vinculação, indexação, consulta da memória e preparação na esteira com respostas de teste explícitas.
- Compose atualizado: PostgreSQL, Redis, API, worker e frontend saudáveis; readiness retornou todos os checks `ok`. A migração foi aplicada sem apagar os dados da instância local.
