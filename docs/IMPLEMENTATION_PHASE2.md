# Integrações, cards e avisos para celular

## Funcionalidades implementadas

- Configuração web persistente: organização/projeto Azure, vínculo com projeto local, PAT, URL Ollama, modelo do planejador, token/chat Telegram e intervalo de sincronização. PAT e token do bot são cifrados com Fernet antes de gravar; UI só recebe flags de presença. Substituição e remoção de tokens explícitas.
- Cliente Azure DevOps REST 7.1: WIQL de itens atribuídos à identidade do PAT (`@Me`), lotes de até 100, descrições, critérios de aceite, prioridade, estado, iteração, comentários e cards relacionados. Falhas 401/403/404/429/5xx tratadas sem expor credenciais. Leitura dos cards independe do Ollama.
- Sincronização manual ou periódica opcional. Item e snapshot identificados por ID Azure e revisão; revisões repetidas não geram duplicatas. Redis coordena sincronizações concorrentes. A primeira sincronização cria base sem inundar o celular com cards antigos.
- OllamaProvider central: modelos instalados, detalhes/capacidades, chat, streaming, ferramentas, saída estruturada, embeddings, timeouts e limite inicial de uma chamada concorrente por processo. Planejamento usa JSON Schema e Pydantic, limitado a duas tentativas e a um contexto resumido. Plano é proposta com fatos/hipóteses/perguntas/risco/validação, etapas e dependências acíclicas.
- Plano proposto por card e aprovação manual, ambos persistidos e auditados. O plano usa somente referências de repositórios do projeto local associado. Ainda não lê o código ou executa mudanças.
- Telegram Bot API oficial: descoberta de chats após `/start`, envio de teste, notificações de novos cards, mudança de estado e planos propostos. Intenções ficam no PostgreSQL em outbox com chave de deduplicação, até cinco tentativas e intervalo crescente. UI mostra entregues/pendentes/falhas e permite reencaminhar falhas.
- Frontend: Configuração, Azure Boards com filtros de estado/tipo/prioridade/iteração, card e comentários, relações, planos e aprovação.
- Migrations versionadas `0002_integrations` e `0003_project_link`, sem apagar projetos/repositórios existentes.

## Arquivos principais

`backend/src/mimir/integrations.py`, `integration_api.py`, `workflows.py`, `worker.py`, `models.py`, `schemas.py`; migrations `0002_integrations.py` e `0003_project_link.py`; `frontend/src/components/SettingsPanel.tsx`, `BoardsPanel.tsx`; `frontend/src/app/api/backend/[...path]/route.ts`; contratos OpenAPI/TypeScript gerados; `compose.yaml`.

## Decisões e limites

Apenas uma organização/projeto Azure é configurável por instalação nesta etapa. A mudança de origem com cards sincronizados retorna 409 para impedir mistura de históricos. A consulta alcança os 200 cards atribuídos mais recentes por sincronização; uma paginação completa fica pendente. Cards relacionados são lidos da API Azure sob demanda (até 10 por consulta). Comentários recentes ficam limitados a 100.

Ollama aceita somente endereços HTTP locais permitidos (`localhost`, `127.0.0.1`, `host.docker.internal`, `ollama`). Inferência usa exclusivamente o modelo local; Telegram e Azure exigem rede externa. Planos são rascunhos gerados sob comando do usuário e só ganham aprovação após clique; aprovação não inicia execução de código. O conteúdo Azure é tratado como dado não confiável no prompt.

Notificações são entrega ao menos uma vez: queda após aceitação pelo Telegram e antes da confirmação no banco pode repetir um aviso. Sem token/chat configurados, nada é enviado. As mensagens não incluem descrições completas, comentários ou segredos. O status notificado é o estado do card Azure; status de execução de agente entra quando houver executor funcional.

Credenciais reais Azure/Telegram não estavam disponíveis nesta sessão. Seus contratos HTTP foram testados com mocks; a conexão real precisa ser validada após informar tokens no Mimir. Ollama local foi encontrado com `qwen2.5-coder:14b` e é acessível a partir da API Docker. Uma chamada real com card fictício e a validação final gerou plano estruturado com cinco etapas e duas validações. `MIMIR_ENCRYPTION_KEY` fica no `.env` ignorado pelo Git; perder a chave exige reconfigurar os tokens.

## Verificação

- pytest local: **25 passaram, 1 pulado** (PostgreSQL não exposto no host); no profile Docker, **26 passaram**, incluindo migrações e pgvector reais.
- Vitest: **9 passaram**; Playwright: **3 passaram** (incluindo persistência no PostgreSQL real); TypeScript e build Next.js passaram.
- Readiness de API, PostgreSQL/pgvector, Redis e worker confirmado após migration `0003_project_link`.
- Próxima fase: refinamento editável/aprovável, memória de código e execução isolada com gates e revisão, antes de habilitar conclusão automática ou entrega.
