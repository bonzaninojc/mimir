# Fase 5 — Gates, revisão e aprovação

## Implementado

- Migration `0006_validation_delivery`: tentativas, diff/hash, parecer e aprovação em `executions`; `gate_evidence` registra status, código, duração e log por gate/repositório/tentativa.
- API prepara snapshots e diff Git de até cinco checkouts locais e 300 MB combinados, com limites de arquivo/diff e recusa de padrões de segredo. O checkout precisa de commit `HEAD` e mudanças visíveis no diff.
- Serviço `gate-runner` separado, sem rede ou credenciais, roda em cópia temporária. Para Node, executa scripts `build`, `lint`, `test`; para Python, `compileall`, `ruff check`, `pytest`. Script ausente bloqueia o gate. Cada comando tem 180 segundos e log limitado a 64 KB.
- Worker importa evidências duráveis, aciona o Reviewer Agent pelo Ollama em sessão separada e persiste resumo, achados e decisão. Achados críticos/maiores impedem a aprovação mesmo com parecer `approve`.
- Esteira avança por Validação, Revisão e Entrega conforme o estado real. A interface apresenta logs, diff, hash, achados, até três tentativas de correção manual, rejeição com motivo e aprovação final humana. `COMPLETED` só é aceito com todos os gates da tentativa atual aprovados, parecer favorável e hash íntegro.

## Limites

O Mimir não modifica o checkout original, não cria worktree persistente, não corrige código automaticamente e não faz merge, push nem deploy. A recuperação é manual: corrigir o checkout e reexecutar gates até o limite de três tentativas. Dependências precisam estar disponíveis no snapshot, pois o runner não tem rede. O Reviewer Agent requer modelo Ollama disponível; sua indisponibilidade deixa a execução bloqueada, com opção de repetir a revisão. O diff é calculado contra `HEAD` e não representa alterações ignoradas pelo Git. A aprovação conclui apenas o registro interno do Mimir.

## Verificação

- Backend local: Ruff/formatação aprovados; **37 passed, 1 skipped**. PostgreSQL descartável em Docker: **38 passed**, incluindo migration `0006_validation_delivery`; banco de teste encerrado.
- Frontend: TypeScript, Prettier, build de produção e **10 testes Vitest** aprovados. Playwright: **5 passed, 1 skipped**; fluxo de logs, diff e aprovação validado com respostas de teste explícitas.
- Runner real: jobs Python e Node descartáveis confirmaram build, lint e teste. Uma falha de lint Python foi registrada e, após correção, os três gates passaram. Um teste executado como UID 10002 confirmou ausência de acesso à fila privada e nenhuma capacidade Linux efetiva.
- Compose local atualizado com API, worker, runner, frontend, banco e Redis; readiness inclui `gate_runner` e retornou todos os checks `ok` após a migração.
