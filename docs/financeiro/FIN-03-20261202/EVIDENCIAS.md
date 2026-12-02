# Evidências FIN-03 — 02/12/2026

Somente fixtures sintéticas e HTTP simulado. Nenhuma conta, credencial real,
API operacional Mercado Pago, túnel/webhook HTTPS ou cobrança foi usada.
O código público do SDK foi lido como referência e comparado offline;
nenhum SDK/dependência foi instalado.

## PostgreSQL independente

| Item conferido antes de Django | Evidência |
| --- | --- |
| Versão | PostgreSQL 17.12 |
| System identifier, controle e SQL | `7714782238999760496` |
| Diretório novo | `PI/.zenwaste-agent/fin03/pgdata` |
| Endereço/porta | `127.0.0.1:55477` |
| Papel exclusivo | `fin03_owner` |
| Bancos iniciais não-template | Somente `postgres` |
| Relações iniciais em public | Zero |
| Bancos criados depois da conferência | `fin03_migracao`, `test_zenwaste_fretes_fin03` |

O runner verifica ID, diretório, usuário, porta e whitelist de bancos antes de
`django.setup()`. Não importa `app.settings`/`.env`. Bloqueia conexões psycopg2
fora do cluster e resolução/conexão de sockets externos durante os testes.
Os logs registram `CONEXOES_FORA_DO_ESCOPO 0`. O teste negativo com system ID
`0` foi recusado com `IDENTIDADE_DIVERGENTE`, antes de configurar Django.

O subprocesso de interrupção da FIN-02 foi adaptado exclusivamente para admitir
o perfil offline FIN-03, mantendo sua verificação de ID/porta/usuário e o perfil
FIN-02 anterior. Não tenta usar o antigo cluster durante a nova regressão.
Após a validação final, o cluster FIN-03 foi encerrado por `pg_ctl -m fast`;
`pg_controldata` confirmou o mesmo system identifier e estado `shut down`.
Os bancos e seus arquivos locais não foram publicados nem apagados.

## Comandos reproduzíveis

Na worktree `feature/fin-03-orders-greis-20261202`, diretório `BackEnd`, usando
Python/Django do ambiente do projeto e um cluster novo preparado/verificado:

```powershell
python -X utf8 -B -m pedidos.testes_fin03.executar --system-id <ID_VERIFICADO> --data-dir <DIRETORIO_VERIFICADO> migration
python -X utf8 -B -m pedidos.testes_fin03.executar --system-id <ID_VERIFICADO> --data-dir <DIRETORIO_VERIFICADO> check
python -X utf8 -B -m pedidos.testes_fin03.executar --system-id <ID_VERIFICADO> --data-dir <DIRETORIO_VERIFICADO> test pedidos produtos anuncios comercializacao fretes mtr esg mercado
python -X utf8 -B -m pedidos.testes_fin03.executar --system-id <ID_VERIFICADO> --data-dir <DIRETORIO_VERIFICADO> test pedidos.testes_fin03 pedidos.testes_fin02 pedidos.test_financeiro
```

O runner não provisiona/inicia cluster nem acessa o principal. Ajustes de porta,
papel e nomes exigem manter a whitelist do perfil offline correspondente.
Ambiente utilizado: Windows, Python do projeto, Django 6.0.4, sem mudanças nas
dependências. Testes de aplicação usam PostgreSQL, não SQLite.

## Resultados verificados

- Migration 0013 existente + 0014 nova: aplicação/reversão/reaplicação em banco
  de migrations isolado, com legado sintético anterior. PKs, campos antigos,
  valores, referências e proveniência desconhecida preservados. A 0014 só
  substitui dois checks; não altera triggers ou dados históricos.
- `check`: sem problemas; `makemigrations pedidos --check --dry-run`: sem drift.
- Rodada ampla: **663 testes aprovados em 780,865 s**, incluindo FIN-01/FIN-02,
  38 cenários FIN-03 disponíveis naquela rodada e regressões de pedidos,
  estoque, anúncios, comercialização, fretes, MTR, ESG e mercado/sugestões.
- Rodada financeira final: **133 testes aprovados em 169,475 s**, incluindo
  **41 FIN-03** (21 contratos/assinatura + 20 transacionais), **44 FIN-02** e
  **48 FIN-01**. Exit 0 e zero conexões fora do escopo. As rodadas têm
  sobreposição e não devem ser somadas.
- Super Brain: preflight sem conflitos; validador aprovado e 9 testes de
  coordenação aprovados. Branch FIN-02 e checkout original preservados.

Primeira rodada focada: 37 testes, um erro de preparação do cenário quote.
O executor Django desativa DEBUG; o fluxo legado de cotação exige DEBUG/sandbox.
Foi acrescentado override somente à classe de testes, sem alterar essa regra
da aplicação. A rodada ampla posterior passou incluindo o cenário corrigido.

Depois da rodada ampla, a revisão acrescentou retenção dos recursos observados
com prova incompleta, validação UUID antes da intenção, verificação adicional
de identidade busca/GET e vetores/testes concorrentes. A rodada financeira de
fechamento valida esses ajustes, além das regressões FIN-01/FIN-02.

Uma tentativa anterior dessa rodada (133 testes) teve dois erros de preparação
e limpeza do mesmo teste por timeout de conexão local ao PostgreSQL (5 s).
O corpo do teste não chegou a executar. Identidade do cluster reconferida;
reteste isolado passou (1 teste, 1,416 s), sem alterar código ou timeouts.
A rodada final de 133 acima passou integralmente com a mesma configuração.

Sintaxe de todos os arquivos de pedidos conferida por AST; diff revisado e
`git diff --cached --check` aprovado. Nenhuma alteração em FIN-02 original,
configuração compartilhada, lockfile, frontend ou migration 0013.
Revisão dos 23 arquivos do diff e verificação básica de padrões de credencial/
chave privada: nenhum segredo real ou arquivo local incluído. As chaves de
assinatura publicadas são fixtures identificadas como fictícias.

## Matriz FIN-00 e cobertura

| Casos | Evidência exercitada |
| --- | --- |
| FIN-T01/T02/T03 | Replay com mesmo corpo/chave, chave inválida antes da intenção, conflito de namespace, uma intenção e no máximo um POST entre workers |
| FIN-T04/T05 | Resposta perdida após criação no fake, novo adapter recupera por referência/GET, sem segundo POST; busca vazia conserva a incerteza e reserva; interrupção real no subprocesso da regressão FIN-02 |
| FIN-T06/T07 | HMAC/headers ausentes ou adulterados, query repetida, ID query/body divergente, body monetário forjado; GET autoritativo prevalece |
| FIN-T08 | Divergência de total/pago/moeda/referência/order/payment/recebedora/aplicação/ambiente/variante não confirma o pagamento local |
| FIN-T09 | Inbox commitada antes do ACK, duplicata, ID conflitante, órfão reprocessável e mensagem fora de ordem |
| FIN-T10/T11/T17 | Confirmações tardias, cancelamento concorrente, falha de baixa e reprocessamento preservados nos testes FIN-02 MOCK |
| FIN-T12/T25 | Material em pedido com frete cotado continua 20,00, não 145,50; sem contratação/baixa/MTR pelo adapter; pré-condições legadas mantidas |
| FIN-T14/T15/T26 | Namespace/recebedora/empresa, produção bloqueada, modo sozinho sem capacidade recusado, fonte incompleta sem indicadores reais |
| FIN-T19 | Fatos posteriores MOCK preservados; estados posteriores/desconhecidos Orders ficam indeterminados/incompletos, sem executar refund ou movimentar estoque |
| FIN-T27 | Timeout, transporte indisponível, 429/5xx, 401/404, Retry-After persistido, retries limitados e consulta de órfão |

HTTP simulado verifica URLs, método, Bearer fictício, cabeçalho idempotente,
corpo serializado, timeout e limite. O teste transacional usa segunda conexão
para observar a intenção/lease commitada antes do POST falso. Nenhuma chamada
HTTP ocorre sob atomic/locks. Respostas não divulgam `client_token`, segredo,
assinatura ou payload bruto; erros e auditoria são sanitizados.

## Vetor independente da assinatura

Conferido com o [validador oficial fixado](https://github.com/mercadopago/sdk-python/blob/69bef386a973c31f3e6eecb965da0fd1ea91a886/mercadopago/webhook/validator.py),
blob `637bf357e4311ff5c2f75f1103805d6c1707d0d6`, carregado apenas em ferramenta
local offline. O vetor fixo também está no teste versionado.

```text
Segredo público fictício: assinatura-sintetica-publica-fin03
Manifest: id:ORDTST000000000000000000000001;request-id:fixture-request-1;ts:1800000000;
HMAC: a2fcfaf6cc7d638718d7328c5642ac6eb4534374ed03f4c6b1d6f159942bb9ea
```

Relógio igual ao timestamp e drift de 300 s: aceitos por ambos; 301 s: recusado
por ambos. Caixa do ID preservada. O exemplo documental em milissegundos não
habilita fallback: a divergência e demais pendências estão no relatório.

## Limites da evidência e FIN-05

Não comprova disponibilidade de Orders na aplicação do ZenWaste, contrato real
de credenciais, recebedora/pagadora, ambiente, assinatura de uma entrega real,
liquidação, tarifas, completude de eventos ou consistência do provedor.
As provas incompletas continuam pendentes, mesmo quando o fake retorna
processed/accredited. O estoque, MTR e indicadores não são liberados por isso.
O ensaio oficial com contas de teste é FIN-05, com autorização própria.

Sem frontend modificado; Vitest/TypeScript/build não foram repetidos nesta
entrega de backend. Nenhum banco principal, merge ou deploy.
