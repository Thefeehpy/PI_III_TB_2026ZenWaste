# FIN-05 — Evidências da preparação offline

Preparação `FIN05-PREPARO-20261203` em 03/12/2026, por `codex-greis-win01`. Preflight inicial sem claims ou conflitos. Claim oficial publicada em `533b314806817a5655cd9f5643e4a56bfd72bbc7` antes das edições.

## Base revisável

`backend-pg` estava em `cc201cefe28404e5ff2be86dc70ce175a3df0a62`. Os PRs #40 (`7d346e9`), #43 (`b9da417`), #44 (`a161811`) e #45 (`4a7da2a`) foram conferidos em rascunho. A base `feature/fin05-base-greis-20261203` em `a0bfe6caa6eb48d15bccde2d64ae70d7da8ed87f` vem de `4a7da2a` e acrescenta somente o commit específico do #43. A FIN-02 já existe na ancestralidade do #45. As branches dos PRs permanecem como foram publicadas.

Os conflitos de `persistencia.py` e `despacho.py` foram resolvidos preservando a revisão e a reserva em #45 e a conferência de modo, namespace e limite de retry em #43. A observação continua sendo avaliada depois da consulta ao fake. Os guards de execução sem rede, não confirmação e não cumprimento de Orders continuam ativos. O resumo abaixo é o diff da preparação sobre a composição.

- O executor local oferece um perfil `fin05`, com lista fechada de host, porta, papel e bancos. A configuração reutiliza os seeds MOCK e os executores de migration da FIN-03 em um cluster novo. O socket do Python no perfil recusa conexões fora do PostgreSQL local e a resolução fora dos destinos necessários ao Django.
- O Playwright usa `FIN05_OFFLINE=1` para selecionar Django `127.0.0.1:8005` e Vite `localhost:8085`, sem tocar nas portas do ensaio FIN04-API. A resolução de hosts externos está bloqueada, assim como requisições de página fora das origens locais. Os quatro endpoints de checkout usam HTTP real apenas no loopback. O fake externo da FIN-02 segue independente do banco Django.

## Verificações observadas

PostgreSQL 17 descartável em `.zenwaste-agent/fin05/pgdata`, `127.0.0.1:55477`, papel `fin03_owner`, system identifier `7715109540765714236`. Identidade conferida por `pg_controldata` e por SQL antes do Django. Inicialmente só existia `postgres` e não havia relações em `public`. Os bancos `fin03_migracao` e `test_zenwaste_fretes_fin03` são exclusivos deste cluster. O executor recusou o identificador incorreto antes de inicializar Django.

| Verificação | Resultado |
| --- | --- |
| Migrations 0013 e 0014 em PostgreSQL | Aplicação, reversão e reaplicação passaram. Legado sintético preservou PK, valores, referência e proveniência desconhecida. |
| Django check e drift | Sem problemas e sem alterações de modelagem detectadas em `pedidos`. Nenhuma migration nova. |
| Regressão financeira com HTTP simulado | **141/141** em 194,624 s. FIN-03, FIN-02, contratos FIN-01 e API FIN04-API, inclusive queda real do subprocesso fake da FIN-02, assinatura em fixtures, retry, conciliação, concorrência e guardas de cumprimento. O executor bloqueou rede externa e reportou zero conexões fora da lista de bancos permitidos. |
| E2E MOCK na base composta | **7/7** no Chrome em 1,1 min. Revisão, quatro endpoints, redirecionamento local, retorno, inbox, confirmação, recarga, resposta perdida, concorrência, revisão alterada, troca de empresa e pagamentos legados de cartão/Pix sandbox. |
| Checagem dos arquivos alterados | ESLint e `git diff --check` passaram. O preflight e o validador de contexto verificaram a claim. |

No pedido fictício `00000000-0000-4000-8000-16efa1d20401`, a auditoria local observou uma tentativa, uma sessão fake, um despacho e uma confirmação. O material foi de 2.000 centavos, o frete separado de 12.550 e o total comercial de 14.550. A fonte financeira retornou `producao_comprovada=false` e `elegivel_intelligence=false`. [Captura da confirmação MOCK pelo Django](evidencias/mock-confirmado-no-django.png)

O Django, o Vite e o PostgreSQL desta preparação foram encerrados após a validação. Os dados fictícios permanecem no diretório descartável e os serviços da FIN04-API continuam independentes. Nenhum teste acessou API do Mercado Pago, credenciais de teste do provedor ou webhook público.

## Reprodução no ambiente descartável

Utilize um cluster de identidade conhecida e recém-criado somente no loopback. Consulte o [ensaio FIN-03](../FIN-03-20261202/EVIDENCIAS.md) para criar o banco `fin03_migracao` no cluster verificado. Os comandos abaixo usam o novo diretório e a identidade desta preparação.

```powershell
# A partir da raiz da worktree FIN-05.
$pi = 'C:\Users\greis\Documents\gustavo\PI'
$env:FIN04_PYTHON = Join-Path $pi 'PI_III_TB_2026ZenWaste/.venv/Scripts/python.exe'
$env:FIN04_PGDATA = Join-Path $pi '.zenwaste-agent/fin05/pgdata'
$env:FIN04_SYSTEM_ID = '7715109540765714236'
$pg = 'C:/Program Files/PostgreSQL/17/bin'
& "$pg/pg_ctl.exe" -D $env:FIN04_PGDATA -l (Join-Path $pi '.zenwaste-agent/fin05/postgres.log') -o '-h 127.0.0.1 -p 55477' -w start

Set-Location BackEnd
$cluster = @('--system-id', $env:FIN04_SYSTEM_ID, '--data-dir', $env:FIN04_PGDATA)
& $env:FIN04_PYTHON -X utf8 -B -m pedidos.testes_fin03.executar @cluster migration
& $env:FIN04_PYTHON -X utf8 -B -m pedidos.testes_fin03.executar @cluster check
& $env:FIN04_PYTHON -X utf8 -B -m pedidos.testes_fin03.executar @cluster test pedidos.testes_fin03 pedidos.testes_fin02 pedidos.test_financeiro pedidos.ensaio_fin04.test_api
& $env:FIN04_PYTHON -X utf8 -B -m pedidos.ensaio_fin04.executar @cluster --perfil fin05 preparar
& $env:FIN04_PYTHON -X utf8 -B -m pedidos.ensaio_fin04.executar @cluster --perfil fin05 servir
```

Em outro terminal, na raiz da mesma worktree, configure `VITE_FIN04_CHECKOUT_MOCK=true` e `VITE_API_URL=http://127.0.0.1:8005/api`. Inicie `npm run dev -- --host localhost --port 8085 --strictPort`. Em um terceiro terminal, repita as três variáveis `FIN04_*` acima, defina `FIN05_OFFLINE=1` e rode `npx playwright test --config tests/pagamentos/playwright.fin04-api.config.ts`. Cada execução usa um lote de fixtures distinto.

A reprodução de migration reverte e reaplica as migrations financeiras somente no banco descartável para o teste com legado. Use um banco de migration vazio para repetir essa etapa. Para o ensaio oficial, preparar um pedido exclusivo e o ambiente aprovado no [plano](PLANO_ENSAIO.md).

## Limite da evidência

**Testado** significa transporte HTTP injetado ou navegação ponta a ponta com o fake. A rodada confirma estrutura, persistência e estados da aplicação. **Aguardando autorização** inclui aplicação/contas concretas, identidade operacional das partes e do ambiente, webhook e HMAC observados, ordem do provedor, estado de liquidação e completude. Produção e indicadores permanecem fechados.
