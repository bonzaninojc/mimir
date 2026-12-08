# Mimir

Mimir é uma aplicação local para acompanhar trabalho de desenvolvimento desde um card do Azure Boards até a validação de um diff. Ela reúne refinamento e planejamento com Ollama, contexto de código, uma esteira de execução, gates de qualidade e aprovação humana. O objetivo é tornar cada decisão e evidência consultável antes da conclusão de uma tarefa.

**Estado atual:** o Mimir já sincroniza cards, propõe planos, valida alterações feitas em um checkout local e registra revisão independente. Ele ainda **não escreve código automaticamente**, não cria pull requests e não faz merge ou deploy. Esta distinção importa para quem for demonstrar ou adotar o projeto.

## O que está disponível

| Área | Comportamento atual |
| --- | --- |
| Azure Boards | Sincroniza cards atribuídos à identidade do PAT, guarda revisões e mostra detalhes e relações. |
| Ollama e agentes | Refinement, Planner e Reviewer usam modelos locais. É possível criar/remover agentes e editar instruções, modelo e estado ativo. |
| Planejamento | Refinamento editável e plano estruturado com etapas, ambos sujeitos à aprovação humana. |
| Memória de código | Indexa seletivamente um checkout local e oferece trechos com caminho e hash ao Planner. |
| Esteira e Qualidade | Mostra o estágio de cada card, execuções, etapa atual, tempo ativo, logs e histórico. Gates podem ser pausados, retomados ou cancelados. |
| Gates | Executa build, lint e testes de Node ou Python em snapshot isolado. Executa Robot Framework quando encontra suítes `.robot`. |
| Revisão e entrega | Um Reviewer Agent separado analisa o diff e as evidências. Há até três validações; a conclusão exige aprovação humana. |
| Telegram | Avisa sobre novos cards, planos e eventos da execução que pedem atenção, usando uma fila persistente. |

Os gates e a revisão existem hoje. A **geração automática de alterações** e a **correção automática após falhas** são metas futuras.

## Início rápido

Requisitos: Docker com Compose v2, daemon ativo e portas locais `3000` e `8000` livres. Ollama, Azure DevOps e Telegram podem ser configurados depois que a aplicação iniciar.

```sh
cp .env.example .env
```

Preencha no `.env` as três variáveis obrigatórias:

- `POSTGRES_PASSWORD`: senha do banco. Use apenas caracteres hexadecimais para evitar problemas na URL de conexão.
- `MIMIR_API_TOKEN`: token local da API com pelo menos 32 caracteres.
- `MIMIR_ENCRYPTION_KEY`: chave Fernet que cifra os tokens das integrações no banco.

Você pode gerar senha e token com `python3 -c 'import secrets; print(secrets.token_hex(32))'`. Gere a chave Fernet com `python3 -c 'import base64, os; print(base64.urlsafe_b64encode(os.urandom(32)).decode())'`. Use valores diferentes para cada variável. **Não versione o `.env` e preserve a chave Fernet**: sem ela, os tokens salvos não podem ser lidos.

```sh
docker compose up --build -d
docker compose ps
```

- Interface: [http://localhost:3000](http://localhost:3000)
- Documentação da API: [http://localhost:8000/docs](http://localhost:8000/docs)
- Saúde: `http://localhost:8000/health/live` e `http://localhost:8000/health/ready`

O Compose aplica migrations antes de iniciar API e worker. PostgreSQL e Redis não são publicados no host. `docker compose down` mantém os volumes; `docker compose down -v` apaga os dados persistidos.

## Primeiro fluxo completo

1. Em **Projetos**, cadastre um projeto e associe a URL HTTPS de um repositório.
2. Em **Configuração**, associe o projeto local a uma organização/projeto do Azure DevOps. Salve um PAT com permissão **Work Items: Read** e sincronize os cards em **Azure Boards**. O PAT determina a identidade consultada por `@Me`.
3. Instale e inicie o Ollama no computador, baixe um modelo com saída estruturada e selecione-o em **Configuração**. No Docker, o endereço padrão é `http://host.docker.internal:11434`.
4. Abra um card, gere e aprove seu refinamento e plano. Ajuste instruções ou modelos em **Agentes** quando necessário.
5. Coloque um checkout Git do repositório em `repositories/<nome>` dentro deste projeto. Ele precisa ter um commit `HEAD`. Vincule essa pasta relativa ao repositório em **Projetos** e clique **Indexar agora**.
6. Faça uma alteração no checkout. Na **Esteira**, prepare a execução do plano aprovado e inicie os gates. Um checkout sem diff em relação a `HEAD` não pode ser validado.
7. Consulte logs e resultados em **Esteira** ou **Qualidade**. Se um gate falhar, corrija o checkout e use **Validar correção**. Após gates e revisão favoráveis, examine o diff e aprove ou peça correções.

**A aprovação do plano não inicia desenvolvimento automático.** Hoje, as mudanças do passo 6 são feitas por uma pessoa ou por uma ferramenta externa ao Mimir. A aprovação final conclui o registro dentro do Mimir, sem publicar o código.

## Configurar avisos no celular

Crie um bot com [@BotFather](https://t.me/BotFather), salve o token em **Configuração**, envie `/start` ao bot e use **Buscar meu chat** para selecionar o chat ID. O botão **Enviar teste** confirma a entrega. O worker precisa de internet para enviar mensagens ao Telegram.

A primeira sincronização Azure cria a base sem avisar sobre todos os cards antigos. Depois dela, novos cards e mudanças de estado geram avisos. A execução avisa quando um gate falha ou bloqueia, quando a revisão pede correção e quando um diff espera aprovação. A outbox tenta reenviar falhas até cinco vezes. Não são enviados segredos, descrições completas ou comentários dos cards.

## Como a validação funciona

O Mimir calcula um diff Git contra `HEAD`, verifica padrões de segredo e prepara um snapshot de até **cinco repositórios**, limitado a **300 MB** no total. O `gate-runner` usa uma cópia temporária, sem rede e sem credenciais. A API e o worker montam os checkouts originais somente para leitura.

| Projeto | Gates exigidos |
| --- | --- |
| Node com `package.json` | Scripts `build`, `lint` e `test` definidos no projeto. |
| Python com `pyproject.toml` | `compileall`, `ruff check .` e `pytest -q`. |
| Qualquer projeto com suíte `.robot` | Robot Framework adicional aos gates acima. |

Cada gate tem limite de 180 segundos. Resultados, duração e logs são persistidos; a interface mostra a cauda do log durante a execução, com atualização a cada dois segundos. **Pausar/Retomar** controla os processos dos gates; a chamada ao revisor Ollama ainda não é pausável. Um resultado atrasado após **Cancelar** não reabre a execução. Os gates usam dependências que já estejam no snapshot ou na imagem do runner; não instalam pacotes pela rede. Bibliotecas externas de suítes Robot exigem adaptação da imagem.

Se algum gate ou o Reviewer falhar, a correção é manual e pode ser revalidada até o limite de três tentativas. O Reviewer precisa estar ativo e ter um modelo Ollama configurado. Um parecer favorável sem achados críticos ou maiores libera o diff para decisão humana.

## Arquitetura

```text
Navegador
   |
Frontend Next.js (proxy local com allowlist)
   |
API FastAPI ---- PostgreSQL/pgvector (estado, eventos, evidências)
   |          \\ Redis (coordenação e heartbeat)
   |
Worker Python ---- Azure Boards / Ollama / Telegram
   |
Spool privado ---- gate-runner isolado, sem rede
```

O backend fica em `backend/src/mimir`, a interface em `frontend/src`, as migrations em `backend/migrations` e os contratos OpenAPI em `packages/contracts`. Segredos do Azure e Telegram são cifrados antes de entrar no PostgreSQL; a chave fica no ambiente. O token da API permanece no servidor do frontend. As portas publicadas pelo Compose usam `127.0.0.1`; a instalação atual é para **um usuário em máquina local**, sem login multiusuário.

## Desenvolvimento e verificação

Backend: Python 3.12+. Frontend: Node 22+. Dependências fixadas em `backend/requirements.lock`, `backend/requirements-dev.lock` e `frontend/package-lock.json`.

```sh
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.lock
.venv/bin/pip install --no-deps -e .
.venv/bin/pytest
.venv/bin/ruff check .
```

```sh
cd frontend
npm ci
npm run typecheck
npm test
npm run format:check
npm run build
npx playwright install chromium
npm run test:e2e
```

O teste de PostgreSQL é pulado localmente quando nenhum banco descartável foi configurado. Para validar migrations e pgvector sem usar o banco da aplicação:

```sh
docker compose --profile test run --build --rm backend-tests
docker compose --profile test stop test-postgres
```

Os testes E2E padrão usam respostas de teste explícitas. Com a stack Compose saudável, `MIMIR_E2E_LIVE=1 npm run test:e2e` também verifica cadastro/reload contra o PostgreSQL real e deixa registros com prefixo `E2E` no banco da aplicação. Para atualizar o contrato entre API e frontend, rode `make contracts` na raiz; os arquivos gerados não devem ser editados manualmente.

Antes de propor mudanças, leia [AGENTS.md](../AGENTS.md) e a documentação de [arquitetura](ARCHITECTURE.md), [segurança](SECURITY.md) e [requisitos](REQUIREMENTS.md). A evolução e os limites de cada fase estão em [docs/IMPLEMENTATION.md](IMPLEMENTATION.md) e [docs/ROADMAP.md](ROADMAP.md).

## Problemas comuns

| Sintoma | Verificação |
| --- | --- |
| `health/ready` retorna 503 | Veja `docker compose ps` e `docker compose logs api worker gate-runner`; migrations, Redis ou heartbeat podem não estar prontos. |
| Nenhum card aparece | Confira organização/projeto, escopo do PAT, identidade do PAT e sincronização em Azure Boards. |
| Ollama indisponível | Confira serviço, modelo selecionado e URL acessível a partir do contêiner. |
| Checkout não pode ser validado | Confirme o vínculo da pasta, commit `HEAD` e um diff Git real, sem padrões de segredo. |
| Gate Node ou Robot falha por dependência | Instale dependências no checkout antes do snapshot ou ajuste a imagem do runner; ele não tem rede. |
| Telegram não envia | Confirme `/start`, chat ID e token em Configuração; consulte a fila de notificações e o log do worker. |

## Próximos marcos

1. **Agente de desenvolvimento em worktree isolada**, com ferramentas tipadas de edição e checkpoints. É o passo que permitirá ao Mimir produzir o diff que hoje recebe do checkout.
2. **Gates por projeto e recuperação automática controlada**, incluindo dependências específicas e orçamento de tentativas/tempo.
3. **Entrega após aprovação**, com branch, commit, pull request e atualização opcional do card, sempre mantendo a decisão humana final.
4. **Memória híbrida e histórico mais completo**, com busca vetorial, replay e comparação de execuções.

Também faltam autenticação multiusuário, filtros Azure configuráveis e criação de subtarefas. O escopo detalhado está no [roadmap](ROADMAP.md). Nenhuma métrica de ganho de produtividade ou adoção foi medida até agora.
