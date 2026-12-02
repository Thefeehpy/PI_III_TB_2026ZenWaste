# Evidências FIN-02 — 02/12/2026

## Base, autorização e coordenação

- Preflight executado no clone individual do Super Brain, agente `codex-greis-win01`.
- FIN-00, integração FIN-01 e handoff INT-03 consultados; contrato #38 conferido em
  `cc661cfdd555721e4dbb6b2fcca28752b8c4a17d`, sem incorporar sua implementação.
- Base `origin/backend-pg`: `019f25ea886fdfca26a744026185f9bca6b023b8`, revalidada
  antes da publicação; `git merge-base --is-ancestor 6489111fadc59fc5f3dd2995f3baa1e1a5a0534f origin/backend-pg` retornou 0.
- Plano técnico apresentado e aprovado explicitamente antes das edições.
- Claim publicada por `brain.py start`: contexto `0751cd9e24c8164f093481da8617d332d04774f5`.
  Escopos: backend/pedidos, backend/produtos, tests/pagamentos, tests/pedidos,
  tests/estoque, tests/fretes, database/migrations, api/contracts/pagamentos e docs/financeiro.
- Worktree e branch exclusivas. Nenhum código, migration ou configuração da aplicação
  foi editado antes da claim. Checkout original e branches de outros agentes preservados.

## Identidade e isolamento do PostgreSQL

PostgreSQL 17 novo, provisionado nesta tarefa, sem aproveitar os clusters INT-02/INT-03:

| Atributo | Valor conferido antes de configurar Django |
|---|---|
| System identifier (`pg_controldata` e SQL) | `7714706761687543584` |
| Endereço / porta | `127.0.0.1:55474` |
| Papel exclusivo | `fin02_owner` |
| Diretório | `PI/.zenwaste-agent/fin02/pgdata` |
| Bancos não-template iniciais | Somente `postgres` |
| Relações em `public` no banco inicial | Zero |
| Bancos criados após a conferência | `fin02_migracao`, `test_zenwaste_fretes_fin02` |

O `initdb` registrou aviso do token restrito do Windows e concluiu com sucesso;
diretório, system identifier e servidor foram conferidos. Configuração de teste é
offline, independente de `app.settings`; `.env` principal não foi lido nem copiado.
O runner confere identidade/diretório antes de `django.setup()` e bloqueia conexões
fora do host/porta/usuário e dos três bancos explicitamente permitidos. As execuções
registraram `CONEXOES_FORA_DO_ESCOPO 0`.

SQLite é usado somente no fake externo de testes; a aplicação, migrations,
constraints, locks, rollback e concorrência foram exercitados em PostgreSQL.

## Comandos reproduzíveis

No diretório `BackEnd`, com Python do ambiente do projeto e um cluster independente
preparado conforme a configuração offline, substituindo ID/diretório pelos valores
conferidos do cluster autorizado:

```powershell
python -X utf8 -B -m pedidos.testes_fin02.executar --system-id <ID> --data-dir <DIRETORIO> migration
python -X utf8 -B -m pedidos.testes_fin02.executar --system-id <ID> --data-dir <DIRETORIO> check
python -X utf8 -B -m pedidos.testes_fin02.executar --system-id <ID> --data-dir <DIRETORIO> test pedidos produtos anuncios comercializacao fretes mtr esg mercado
python -X utf8 -B -m pedidos.testes_fin02.executar --system-id <ID> --data-dir <DIRETORIO> test pedidos produtos anuncios comercializacao mercado
```

O runner não provisiona/inicia servidores nem toca no banco principal. Exige o
cluster de teste na porta/usuário definidos na configuração própria da suíte.

## Resultados

- Migration 0013: aplicação, reversão e reaplicação aprovadas no banco exclusivo de
  migrations, com legado sintético criado na 0012. Comparação de todos os campos
  anteriores de Pedido/Tentativa/Evento: iguais; PKs, valores, referência do provedor,
  pagamento vinculado e evento processado preservados. Legado continua desconhecido.
- `check`: nenhum problema; `makemigrations pedidos --check --dry-run`: sem mudanças.
- Primeiros 25 testes FIN-02: aprovados após corrigir o fechamento das conexões do
  fake SQLite no Windows e duas fixtures (órfão e DEBUG de homologação).
- Regressão ampla: 621 testes em 715,620 s; 620 aprovados. Um erro da configuração
  offline: a URL legada `/anuncio` não estava no URLConf de testes. A rota existente
  foi acrescentada exclusivamente ao URLConf de testes e revalidada na rodada final.
- Rodada final dos módulos afetados: **234 testes aprovados em 264,966 s**, exit 0,
  incluindo **44 cenários FIN-02**, os 48 testes dos contratos FIN-01, pedidos,
  estoque, anúncios, comércio e mercado. A rota legada corrigida passou.
  Fretes, MTR e ESG passaram na rodada ampla e não tiveram fonte alterada.
  A união das duas rodadas contém 625 testes distintos aprovados; não são 855 testes distintos.
- `git diff --cached --check`: aprovado; diff restrito aos caminhos da claim,
  sem dependências novas, dados reais ou configuração principal.
- Contexto sincronizado por fast-forward em `1882b7c`; `check_context.py` aprovado;
  nove testes de coordenação aprovados em 45,982 s. Nenhuma governança publicada.

Logs completos são artefatos locais de execução em `.zenwaste-agent/fin02/`;
não contêm dados reais e não são necessários para reproduzir as suítes versionadas.

## Matriz FIN-00 selecionada

Referência: [plano FIN-00](https://github.com/MatheusSantosAmaral/zenwaste-context/blob/dbdeeebdd0f04d2955f0f32bf14e3cfce358e0d5/documentos/matheus_amaral/FIN-00_2026-11-29/PLANO_TESTES_HOMOLOGACAO.md).
Os nomes abaixo estão em `pedidos/testes_fin02/test_fluxos.py`, além da regressão FIN-01.

| Casos | Evidência nesta entrega |
|---|---|
| T01–T03 | Replay de intenção, threads com mesma chave/chaves distintas, unicidade de ocupação/recurso e contexto imutável; sem chamada externa na criação da intenção. |
| T04–T05 | Timeout após commit fake, encerramento real de subprocesso (exit 77), lease expirada, referência/chave/contexto originais e uma única sessão externa; falha após commit financeiro e recuperação. |
| T06–T07 (parcial) | Notificação tipada MOCK, conteúdo divergente com mesmo ID, consulta independente prevalecendo sobre evento antigo. Não testa assinatura/credenciais de PSP real. |
| T08 | Valor, moeda, pedido, tentativa, finalidade, pagadora, recebedora, conta, aplicação, referência, tipo de recurso e ambiente divergentes fecham conciliação. |
| T09 | Inbox commitado antes de processar; duplicatas concorrentes, órfão reprocessável e eventos fora de ordem; conflito durante lease não é apagado. |
| T10–T11 | Confirmação tardia/cancelada preservada; falha depois da saída local faz rollback comercial integral; confirmação persiste e reprocessamento baixa uma vez. |
| T12 | Material com frete de R$ 125,50: obrigação material de R$ 20,00, total combinado R$ 145,50; sem contratar transporte/MTR. Fluxo legado permanece separado. |
| T14–T15 | Leitura por partes/perspectiva; negação para terceira empresa; PROD/HOMOLOG/sandbox não abrem intenção MOCK; legado não é promovido. Não há novo endpoint público. |
| T17 | Cancelamento e conciliação concorrentes; confirmação não é apagada nem convertida em promessa de devolução. |
| T18–T19 (fatos observados) | Refunds parciais distintos e repetidos, chargeback, consulta antiga e omissão em checkpoint posterior; histórico preservado sem segunda movimentação. Comando de refund não implementado. |
| T25 | Pré-condições de coleta/cotação revalidadas na intenção e no cumprimento; regressão dos fluxos existentes. |
| T26–T27 | MOCK nunca comprova produção; ausência/divergência/incompletude fecha elegibilidade; retries finitos, lease antiga, backoff, recuperador limitado e reserva protegida após TTL. |

Leitura adicional: prova de `REPEATABLE READ` com fato posterior commitado por outra
conexão durante a consulta; a primeira leitura mantém revisão/fatos do snapshot
inicial, a seguinte observa a nova revisão. Inbox pendente muda a revisão e fecha
a completude, mesmo sem nova confirmação.

## Limitações verificadas

Sem HTTP financeiro, assinatura real, credencial, conta/app externa, OAuth/Split,
refund comandado, cobrança de frete, frontend ou ensaio produtivo. T13, T16 e T20–T24
não fazem parte deste marco. O fake não prova garantias de um PSP real. Ainda exige
revisão a integração com INT-03, inclusive snapshot comercial conjunto e recebimento
integral; nenhum indicador real foi habilitado. Reservas retidas ou conflitos depois
do limite de retries precisam de decisão operacional futura, sem compensação automática.

Nenhuma migration foi aplicada ao banco principal. Merge, deploy e ativação de
fluxos reais permanecem fora desta entrega.
