# Agentes configuráveis, refinamento e esteira

## Implementado

- Tabela `agent_definitions`, migração `0004_agents_refinement` e oito papéis iniciais. API e interface permitem criar, editar, ativar/desativar e remover agentes. Chave estável preserva a referência usada nos planos; instruções e modelo específicos são lidos nas próximas gerações de Refinement e Planner.
- Propostas de refinamento estruturado com Pydantic: objetivo, fatos confirmados, hipóteses, requisitos, lacunas, perguntas, riscos, critérios sugeridos, subtarefas, dependências e estratégia de testes. O Ollama local gera a proposta em JSON Schema, com resposta validada e no máximo duas tentativas. Conteúdo do Azure é tratado como dado não confiável.
- Tela do card permite editar os campos, aprovar ou rejeitar. Proposta aprovada ou rejeitada fica imutável; cada ação é auditada. Nova proposta pode ser gerada depois.
- Esteira visual atualizada por consulta à API a cada dez segundos. As colunas Recebido, Refinamento, Planejamento e Desenvolvimento são derivadas de cards e propostas persistidos. A coluna Desenvolvimento significa plano aprovado aguardando executor; Validação, Revisão e Entrega permanecem pendentes. A interface nunca avança uma estação com base apenas em resposta do modelo.
- Novas propostas de refinamento podem gerar aviso Telegram pela outbox já existente, quando o bot está configurado.

## Limites e decisões

As instruções são fornecidas pelo usuário autenticado da instalação local. Elas complementam regras fixas que impedem tratar conteúdo do card como comando. Nenhum executor de comandos foi adicionado nesta fase. Os agentes de backend, frontend, banco, QA, revisão e recuperação são configuráveis, mas ainda não executam trabalho; o Planner recebe a lista de agentes ativos como contexto. Um plano aprovado não dispara alterações de código.

A API continua orientada a um usuário local. Remover um agente não remove refinamentos históricos, pois a referência histórica pode ficar nula. A esteira lista até 200 cards sincronizados e suas propostas correspondentes. O estado do Azure é exibido separadamente do estágio interno.

## Verificação

Migração `0004_agents_refinement` validada em PostgreSQL descartável com **30 testes backend passando**. Localmente, **29 passaram e um teste PostgreSQL foi pulado**. Frontend: **9 testes Vitest**, TypeScript e build passaram; **5 testes Playwright** passaram, incluindo cadastro persistente no PostgreSQL real, edição de instruções, esteira e aprovação de refinamento. A instância local preservou os projetos existentes e iniciou com oito agentes padrão. Os cadastros descartáveis criados pelo teste E2E foram removidos após a validação.

## Próxima fase

Indexar arquitetura e contexto do repositório, vincular um checkout local confiável a cada projeto e implementar executor isolado com worktree, comandos permitidos, limites de recursos e rede, checkpoints e cancelamento. Só então habilitar avanço real de Desenvolvimento para Validação, Revisão e Entrega, com gates e evidências persistidas.
