# Evidências da integração FIN-04

Validação em 03/12/2026 com Windows, PostgreSQL 17, Django 6.0.4, Node 26, Vite e Chrome via Playwright. A aplicação usou o banco `fin04_checkout`, e as suítes Django usaram `test_zenwaste_fretes_fin04`, ambos no cluster descartável `7715091291984506872` em `127.0.0.1:55479`. Antes de configurar Django, o cluster tinha apenas o banco `postgres` e zero tabelas em `public`. O diretório foi conferido em `pg_controldata` e por SQL. O teste com ID incorreto foi recusado antes de configurar Django. Os comandos de validação registraram zero conexões fora da lista local permitida.

## Resultado Django e frontend

| Verificação | Resultado |
| --- | --- |
| Schema | Migrations existentes aplicadas, incluindo `pedidos.0013_persistencia_fin02`. `check` e `makemigrations pedidos --check --dry-run` passaram. |
| API Django | **8 casos** passaram em PostgreSQL, com revisão sob lock, replay, escopo de empresa, reserva, inbox e consulta sem chamada ao fake. |
| Playwright conectado | **7 de 7** cenários passaram na rodada final, em 1,2 min. |
| Regressão Django | **250 de 251** passaram na rodada conjunta. O caso restante falhou com timeout PostgreSQL durante preparação e limpeza, antes de validar o corpo do teste. Passou no reteste isolado com o mesmo código e configuração. |
| Vitest | **703 passaram**, 2 TODO preexistentes. Rodada final focada após a correção da revisão: **59 passaram**. |
| TypeScript e ESLint | Checagens do app e configuração Node, lint dos arquivos alterados e `git diff --check` passaram. |
| Build e preview | Build passou com aviso de tamanho de chunk. No Chrome, com a variável do ensaio presente durante o build, o preview manteve os modos conectado e demonstração fechados. O bundle ficou sem a fixture de demonstração e houve zero chamadas de API na rota anônima verificada. |
| Coordenação | Preflight e validador do Super Brain passaram, sem conflito de claims. |

A regressão Django incluiu pedidos, estados financeiros, FIN-02, estoque e fretes. O subprocesso de interrupção da suíte FIN-02 aponta fixamente ao cluster anterior e ficou fora da seleção. O novo E2E verificou a interrupção da resposta HTTP pela recarga e a recuperação da tentativa persistida. As contagens de suítes focadas e de regressão se sobrepõem.

## E2E integrado

O Playwright usa um lote sintético novo a cada execução. React usa o cliente autenticado, Django resolve os quatro endpoints e o PostgreSQL persiste pedido, outbox, tentativa, inbox e conciliação. O fake do provedor usa SQLite independente para persistir a sessão. Nenhum dos quatro endpoints foi interceptado. Os casos legados usam o sandbox local já existente.

| Cenário | Evidência verificada |
| --- | --- |
| Revisão, simulador e retorno | Login pela interface, material de 2.000 centavos, frete de 12.550 centavos, total comercial de 14.550 centavos. Abertura por teclado, nenhuma coleta de cartão no simulador e retorno com `approved=true` mantendo o estado aguardando. |
| Inbox e conciliação | Receber o evento deixou a tentativa em conciliação e sem URL. Processar a inbox confirmou a tentativa. A recarga manteve o ID. |
| Uso concorrente | Três POSTs reais, com chave repetida e chave concorrente. Uma tentativa, um despacho e uma sessão no fake. |
| Perda da resposta do provedor | POST `202`, tentativa preservada após reload, replay explícito com a mesma chave e corpo. Dois despachos para recuperar uma sessão no fake. |
| Perda da resposta no navegador | Recarga enquanto o POST permanecia sem resposta. A tentativa já existia no PostgreSQL. A mesma sessão ficou disponível após a conclusão do despacho, sem segundo POST. |
| Revisão alterada | Mensagem de conflito, revisão atualizada sob nova consulta, zero tentativas. O teste Django cobre também o `409` de POST com digest antigo. |
| Isolamento | A sessão da empresa B não recebe resumo, tentativa ou URL do pedido da A. Tentativa em outro pedido também recebe `404`. A revisão própria da B foi conferida a 390 px. |
| Regressão de pagamento | Pix gera código sandbox e cartão confirma com os dados de teste e token do sandbox existente, nas rotas legadas do Django. |
| Intelligence | A leitura persistida do mesmo pedido confirmado retornou uma evidência com `producao_comprovada=false`. O filtro financeiro usado pela INT-03 retornou `false` para elegibilidade real. |

As primeiras execuções apontaram repetição de chave comercial entre lotes da fixture, mensagem genérica para revisão alterada e busca pelo rótulo errado no botão do cartão sandbox. A fixture recebeu chave por pedido, o cliente passou a tratar digest divergente como conflito e o teste legado passou a usar os controles sintéticos existentes. Uma espera de 5 s também expirou em rodada sob carga, embora o Django tenha concluído o POST. A configuração final espera até 15 s pelos estados observáveis.

## Reproduzir

Use os serviços e os parâmetros do [relatório](RELATORIO.md). Em outro terminal na raiz da worktree, ajuste os caminhos ao cluster verificado.

```powershell
$env:FIN04_PYTHON = 'C:\Users\greis\Documents\gustavo\PI\PI_III_TB_2026ZenWaste\.venv\Scripts\python.exe'
$env:FIN04_SYSTEM_ID = '7715091291984506872'
$env:FIN04_PGDATA = 'C:\Users\greis\Documents\gustavo\PI\.zenwaste-agent\fin04-api\pgdata'
npx playwright test --config tests/pagamentos/playwright.fin04-api.config.ts

$env:NODE_OPTIONS = '--no-experimental-webstorage' # Somente se necessário com Node 26.
npx vitest run
npx tsc --noEmit -p tsconfig.app.json
npx tsc --noEmit -p tsconfig.node.json
npx eslint src/features/checkout-hospedado tests/pagamentos/fin04-api.spec.ts tests/pagamentos/playwright.fin04-api.config.ts
npm run build
```

Para executar os casos Django, use `& $py @ensaio test` no diretório `BackEnd`, com as variáveis do relatório. A regressão ampla selecionou ainda `pedidos.tests`, `pedidos.test_financeiro`, `pedidos.test_coleta`, `pedidos.test_negociacao`, `pedidos.test_cotacao_aberta`, `pedidos.test_fluxo_frete`, `produtos.tests`, `fretes.test_integracao` e a classe FIN-02 com a exclusão descrita acima.

## Capturas

As capturas mostram somente dados fictícios.

- [Revisão conectada no desktop](evidencias/revisao-conectada.png)
- [Retorno aguardando pagamento](evidencias/retorno-aguardando.png)
- [Evento em conciliação](evidencias/inbox-pendente.png)
- [Confirmação MOCK persistida](evidencias/confirmado-no-django.png)
- [Revisão da empresa B no celular](evidencias/revisao-celular-empresa-b.png)

O aceite comprova a jornada com persistência real da aplicação e provedor local fictício. Os campos, redirect e vínculo do provedor oficial seguem para a FIN-05. A API de indicadores produtivos não foi ativada neste ensaio.
