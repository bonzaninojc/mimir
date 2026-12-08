# Segurança e limites

Fase 1 é instalação local de usuário único, sem login multiusuário. API exige token Bearer para leitura de dados e mutações; health público retorna somente status sanitizado. Token é SecretStr na configuração e permanece no proxy servidor Next.js. Sem token, endpoints protegidos retornam 503. Use segredo aleatório de pelo menos 32 caracteres. Não expor a instalação à internet.

Compose publica em 127.0.0.1, não publica banco/Redis. Containers de API/frontend/worker usam usuário não root; serviços recebem somente configuração necessária. Nenhum Docker socket ou credencial Azure é montado. CORS permite somente origens configuradas. Sem acesso de código gerado ao host na Fase 1.

PAT Azure futuro: armazenamento cifrado ou keyring, com chave separada do banco. Segredos nunca são retornados no API ou gravados em auditoria. Logs atuais não registram bodies/tokens/URLs de conexão nem mensagens de exceção de dependências. Descrições e URLs de repositório não entram no audit payload.

Cards, código, comentários e documentos serão dados não confiáveis. Prompt injection não pode ampliar ferramentas: allowlist, schema, política e aprovação são verificados pelo executor. Sem shell arbitrário. Rede de executores negada por padrão, CPU/memória/pids/tempo limitados. Merge/deploy/destruição exigem aprovação humana documentada.

Limitações: sem RBAC, TLS, rate limiting ou secret store de PAT nesta fase. Token local não substitui autenticação multiusuário. Backup/host/volumes ficam sob responsabilidade do operador. Rotacionar token requer reinício de API e frontend.

## Integrações implementadas

Credenciais inseridas na Configuração passam pelo proxy Next.js com token de API no servidor e são cifradas via Fernet antes de persistir no PostgreSQL. O frontend recebe apenas flags `*_configured`, nunca os tokens. A chave de cifra é variável de ambiente do backend/worker, separada do banco e ignorada pelo Git. POST/PUT do proxy exigem `Origin` confiável e JSON; rotas do proxy têm allowlist. Token Azure usa autenticação Basic somente sobre HTTPS em `dev.azure.com`; cliente não segue redirecionamentos. URL Ollama fica restrita a hosts locais conhecidos. Telegram usa HTTPS para a API oficial; o token é parte do endpoint Telegram e não é registrado em logs de aplicação. Erros externos são sanitizados.

O conteúdo do Azure é dado não confiável no prompt do planejador; não há acesso a ferramentas/execução de comandos nessa operação. A notificação inclui apenas título, ID e estado do card ou resumo do plano; não inclui descrições, comentários nem credenciais. A instalação continua de usuário único e publicada apenas no loopback. O Telegram exige saída de rede do worker, mesmo que a inferência de IA seja exclusivamente local.

## Runner de gates

API e worker leem o checkout por montagem somente de leitura e criam um snapshot limitado em um volume privado. O serviço `gate-runner` recebe apenas esse volume: sem rede, tokens, banco, Redis, Docker socket ou montagem dos checkouts originais. Usa raiz de filesystem somente leitura, `/tmp` temporário, limites de memória/CPU/processos e comandos fixos por ecossistema. Cada processo de build/lint/teste perde privilégios para UID 10002, que não consegue ler o volume privado de jobs; o coordenador de runner mantém somente capacidades necessárias para preparar/limpar workspaces. Tempo de 180 segundos por gate, tamanho de snapshot/diff/log limitado. Diff com padrão de segredo é recusado e logs têm padrões de segredo redigidos.

Scripts `npm` e testes Python são código do repositório e podem executar operações arbitrárias **dentro** desse container isolado. Não há garantia de que o detector de segredos reconheça todos os formatos; não coloque credenciais nos checkouts. O runner não altera o checkout original e não tem saída de rede. Os logs, trechos do código e diff persistidos no PostgreSQL requerem proteção de acesso e backup. A aprovação final conclui somente o registro interno, sem merge ou deploy.
