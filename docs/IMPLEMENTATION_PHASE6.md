# Fase 6 — Esteira ao vivo e Robot Framework

## Implementado

- A execução expõe etapa, gate/repositório atuais, tempo ativo e cauda do log do runner. A interface atualiza esses dados a cada dois segundos e mostra o histórico persistido de eventos.
- A aba **Qualidade** lista execuções reais, resume aprovações pendentes e tarefas que exigem atenção e abre as evidências/controles da execução selecionada. O antigo cartão estático "fase planejada" foi removido.
- Durante a validação, **Pausar** suspende o grupo de processos do gate; **Retomar** continua o mesmo processo e desconta o tempo pausado do relógio. **Cancelar** encerra o grupo de processos e fixa o estado `CANCELLED`. Resultados atrasados de jobs cancelados são descartados.
- O runner detecta suítes `.robot` fora de diretórios de dependências e executa Robot Framework 7.5 como gate adicional, com limite de 180 segundos. O resultado fica nas mesmas evidências e é exigido para aprovação final. Não há execução de comando escolhido por modelo.
- Telegram recebe apenas eventos que pedem ação: falha/bloqueio de gate, revisor indisponível, correções pedidas ou diff pronto para aprovação. As mensagens passam pela outbox existente com deduplicação.
- Migration `0007_live_pipeline` registra início, pausa e segundos pausados. O proxy do frontend libera somente as rotas novas dessa execução.

## Verificação

- Backend: 40 testes passaram e um teste dependente do PostgreSQL foi pulado localmente; Ruff e formatação passaram.
- Frontend: typecheck, 12 testes Vitest e build de produção passaram. Playwright: 5 passaram, 1 pulado.
- Stack Docker reconstruído e saudável; migration `0007_live_pipeline` aplicada. Uma suíte Robot mínima passou no runner isolado. Pausa/retomada e cancelamento foram exercitados contra um processo real no contêiner.

## Limites

O painel usa polling de dois segundos, portanto a atualização é quase em tempo real. Pausar e retomar se aplicam aos gates em execução; a chamada ao revisor Ollama ainda não suporta suspensão. O Robot Framework básico está instalado no runner, mas bibliotecas externas usadas pelas suítes precisam estar presentes na imagem ou em um futuro perfil de dependências por projeto. O runner continua sem rede. A criação e correção automática de código permanecem fora desta fase.
