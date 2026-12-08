# Sistema de agentes

Na Fase 1, o worker mantinha apenas heartbeat. Agora também sincroniza cards, entrega notificações, importa resultados de gates e aciona o Reviewer Agent; o Planner gera rascunhos com Ollama. Código de projeto só é executado no runner sem rede.

Refinement e Planner retornam JSON validado por Pydantic. Papéis futuros: backend, frontend, database, QA, reviewer e recovery. Modelos configuráveis por papel, sem nomes fixos. OllamaProvider central oferece limites de concorrência/contexto, timeouts, cancelamento, embeddings e retries limitados para schema inválido. Verificar capacidades antes do workflow.

Plano é DAG; tarefas independentes só concorrem com recursos e locks de escrita. O runner de gates é sequencial por job. Uma resposta do modelo nunca basta como evidência de sucesso. Guard executa validações objetivas; reviewer usa sessão independente e recebe diff/requisitos/testes. Achados críticos ou maiores bloqueiam aprovação mesmo se o modelo responder `approve`.

Estados implementados para a parte de execução: PREPARED → VALIDATING → REVIEWING → AWAITING_APPROVAL → COMPLETED. Falha em gates ou revisão segue para RECOVERY (até três tentativas) ou FAILED; indisponibilidade do revisor segue para BLOCKED. COMPLETED exige gates obrigatórios aprovados, parecer favorável, hash íntegro do diff e aprovação humana. A etapa de agentes que alteram código e a pausa com checkpoint continuam planejadas.

Protocolos em `mimir/contracts.py` são fronteiras para implementação futura, não integrações simuladas.

## Implementado depois da fundação

O Planner Agent gera um rascunho estruturado com Ollama local a partir de dados do card e referências do projeto local. Etapas só podem depender de etapas anteriores, portanto o plano validado forma DAG. O usuário aprova o rascunho na interface. O Reviewer Agent inspeciona o diff após os gates em uma chamada separada, com suas próprias instruções/modelo configuráveis. Este fluxo não cria worktree nem roda agentes de desenvolvimento; correções são feitas pelo usuário no checkout e revalidadas dentro do limite.
