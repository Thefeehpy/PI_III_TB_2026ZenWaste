# Ponte FIN-02 → INT-03

Agente `codex-greis-win01`, tarefa `FIN02-INT03-20261202`. Integração e PostgreSQL
descartável aprovados após proposta técnica. Claim publicada antes das edições em
`ee8d2dc3d8f45cf059a692fa38d1c79a631cec58` do Super Brain.

## Composição para revisão

HEADs conferidos: #36 `b1672c9d9d271e922cbb875b68a5489f0ad0564f`, #38
`cc661cfdd555721e4dbb6b2fcca28752b8c4a17d` e #40
`7d346e93b21a9fc4003b89dfb7daf668c67e9788`, todos em rascunho e não integrados.
`backend-pg` em `019f25ea886fdfca26a744026185f9bca6b023b8`.

A worktree própria `zenwaste-fin02-int03-greis-20261202` parte do #38, que já contém
o #36. Por aprovação específica, os commits `f0f83af` e `7d346e9` do #40 foram
incorporados com `cherry-pick -x`, gerando `e20cbf4` e `80d3c6e`.
Sem conflitos. As fontes de mercado da composição são idênticas ao #38; as fontes
de pedidos/produtos são idênticas ao #40 antes da ponte.

Base fixa: `feature/fin02-int03-base-greis-20261202`, commit
`80d3c6e6289fe58ac40d7041fe2e5dbb396a3701`. Branch da entrega:
`feature/fin02-int03-ponte-greis-20261202`. O PR aponta para essa base de composição,
deixando apenas as alterações da ponte no diff. Os três PRs e suas branches foram
preservados. A composição é uma dependência de revisão; não autoriza sua integração
em `backend-pg`. Após revisão dos pré-requisitos, será necessária integração própria
da ponte na base então vigente, sem incluir novamente as dependências como alterações.

## Leitura na mesma transação

`pedidos.pagamentos.snapshot` concentra o estabelecimento e a validação do snapshot.
O GET da INT-03 abre `atomic` e executa `SET TRANSACTION ISOLATION LEVEL REPEATABLE
READ, READ ONLY` antes da autenticação e da primeira consulta. A autenticação
ZenWaste é explícita no GET; a classe não executa autenticação DRF prévia com acesso
ao banco. Negociações, remessas, confirmações, obrigações, recursos, fatos e inbox
são lidos na mesma conexão PostgreSQL.

`FonteFinanceiraPersistida._ler_no_snapshot()` exige transação ativa, isolamento
`repeatable read` e `transaction_read_only=on`. Não abre outra transação ou conexão.
A entrada pública `ler()` continua exigindo ausência de transação preexistente,
abre seu próprio snapshot e reutiliza a implementação interna. Consumidores atuais
da FIN-02 mantêm a mesma assinatura, DTO e fronteira de commit.

Os dois GETs selecionam `FonteFinanceiraFIN02` no servidor. O serviço interno
`consultar(..., financeiro=...)` mantém a injeção explícita; sem fonte injetada,
seu fallback anterior continua fechado. Não há cache, escrita comercial, consulta
ao PSP, escolha de fonte por cliente ou habilitação por variável de ambiente.
Falhas de leitura continuam retornando `503 CONSULTA_INDISPONIVEL` sanitizado.

## Evidência e política

A ponte mapeia nominalmente os nove campos de `EvidenciaLeitura` para
`EvidenciaFinanceira`: fato, pagadora, comprovação produtiva, referência de comprovação,
hash comercial, conciliação, completude, posteriores e revisão. O fato preserva a
procedência completa (modo, provedor, ambiente, conta e aplicação). A versão
`zw-int-snapshot-v1` é conferida antes da adaptação. Metadados adicionais do recibo
comercial continuam sendo validados pela fonte financeira.

O digest comercial da negociação é recalculado pelos mesmos doze campos do contrato
FIN-02, normalizando IDs como strings, Decimal em formato fixo sem zeros fracionários
finais e ausências como `null`. Não se infere região/qualidade. A checagem de hash
ocorre antes do gate produtivo, inclusive para MOCK. O digest de contexto FIN-01 não
foi alterado. O material permanece separado de frete, usando `TransportePedido.valor_material`
em cotação; não se presume divisão do total combinado.

Não se escolhe uma confirmação quando duas tentativas conflitam. A política da
INT-03 continua exigindo material BRL pago com procedência produtiva comprovada,
conciliação regular, fatos posteriores completos, ausência de estorno/contestação e
recebimento comercial integral. As evidências sintéticas produtivas dos testes são
injetadas somente pelos testes; não correspondem a uma fonte produtiva conectada.

A fonte persistida atual grava MOCK e devolve `producao_comprovada=False`.
A ponte também declara `somente_mock`: lê a evidência e suas revisões, mas mantém
o estado público existente `aguardando_evidencia_financeira`, sem indicadores,
rótulos ou métricas monetárias. Completude e referência de comprovação não são
certificação de produção. Nenhuma API nova ou campo público foi acrescentado.

## Validação e próximo passo

Resultados e comandos em [EVIDENCIAS.md](EVIDENCIAS.md). O teste concorrente insere
um estorno em outra conexão depois da leitura comercial, antes da financeira: o GET
continua vendo o estado anterior e a próxima transação vê o fato e a revisão novos.
Também confere o mesmo PID PostgreSQL e um único SET antes do primeiro SELECT.

Nenhum modelo, migration, dependência, frontend, motor INT-01, fluxo comercial de
pagamento/estoque ou módulo MTR/ESG foi alterado pela ponte. Somente a migration
existente da FIN-02 foi aplicada em PostgreSQL novo, isolado e de identidade conferida.

O próximo passo é revisar este PR e os três pré-requisitos. Uma futura fonte
produtiva deverá provar origem independente, integridade/completude dos fatos e
vínculo comercial, com autorização própria. Merge, deploy, credenciais reais,
Mercado Pago, Gemini, banco principal e ativação de indicadores permanecem fora
desta entrega.
