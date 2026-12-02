# FIN-03 — Checkout Pro Orders com HTTP simulado

Agente `codex-greis-win01`, tarefa `FIN-03-20261202`, em 02/12/2026.
Base aprovada: FIN-02/PR #40, commit `7d346e93b21a9fc4003b89dfb7daf668c67e9788`.
Branch própria: `feature/fin-03-orders-greis-20261202`. O PR é empilhado sobre
`feature/fin-02-persistencia-greis-20261202`; seu diff contém somente FIN-03.
`backend-pg` foi conferida em `cc201cefe28404e5ff2be86dc70ce175a3df0a62`.
Não foram incorporadas mudanças de MTR ou dos PRs de Intelligence.

## Resultado e limites de execução

`pedidos.pagamentos.orders` implementa criação, recuperação, consulta e
verificação HMAC do Checkout Pro **online/manual**, usando os contratos FIN-01
e os serviços duráveis da FIN-02. O nome `AdapterOrdersSimulado` explicita a
restrição da entrega: recebe um transporte injetado declarado sem rede. Não há
transporte HTTP real, SDK instalado, credencial real, rota pública nova,
webhook exposto, ativação por settings ou configuração de produção.

Só aceita material em BRL e recebedora empresarial configurada no servidor.
O valor é o material congelado na obrigação; um item/lote com quantidade inteira
1 preserva a quantidade comercial com três casas no snapshot. Não cobra frete,
centraliza recebimentos ou acrescenta comissão. Tarifas do PSP não foram ensaiadas.

## Contrato oficial consultado

| Operação | Contrato adotado |
| --- | --- |
| Criar | `POST https://api.mercadopago.com/v1/orders`, Bearer privado, `X-Idempotency-Key` UUID estável por tentativa |
| Corpo | `type=online`, `processing_mode=manual`, `total_amount` decimal string, `external_reference`, `items[{title, quantity:1, unit_price}]`, retries de checkout desabilitados |
| Resposta | `id` de order e `checkout_url`; conferir referência, montante, BRL, `user_id` vendedor e `integration_data.application_id` |
| Consultar | `GET /v1/orders/{order_id}`; mesma origem, contexto e credencial configurados no servidor |
| Recuperar sem ID | `GET /v1/orders?begin_date=...&end_date=...&external_reference=...&limit=100`; exigir resultado único e paginação completa, depois GET do mesmo ID |
| Notificar | `type=order`, `data.id` na query, `x-signature`, `x-request-id`; body limitado e identidade query/body iguais |

Fontes: [criação](https://www.mercadopago.com.br/developers/pt/docs/checkout-pro-orders/create-order),
[GET por ID](https://www.mercadopago.com.br/developers/pt/reference/online-payments/checkout-pro/get-order/get),
[busca](https://www.mercadopago.com.br/developers/pt/reference/online-payments/checkout-pro/search-orders/get),
[notificações](https://www.mercadopago.com.br/developers/pt/docs/checkout-pro-orders/notifications)
e [estados](https://www.mercadopago.com.br/developers/pt/docs/checkout-pro-orders/payment-management/status/order-status).
Consulta documental pública não comprova habilitação de conta/aplicação.
Preferences, Checkout Transparente, Point e QR não são fallbacks.

A criação não envia `payer` por inferência: o objeto é condicional e exigiria
email se incluído. Não envia `client_token` a consumidores nem guarda payloads
brutos. Redirect só aceita HTTPS no domínio brasileiro oficial, sem usuário,
senha, fragmento ou porta alternativa, e com o mesmo `order_id`.

Origem única permitida, timeout 10 segundos, corpo JSON máximo 256 KiB, IDs e
headers limitados, rejeição de JSON duplicado/não finito. Não há redirects HTTP
seguidos, retry interno ou chamada selecionada por `resource_url` de webhook.
429 preserva Retry-After limitado a 1–3600 s na outbox; 5xx aguarda ao menos 10 s.
Permanecem o teto de três tentativas e a recuperação limitada da FIN-02.
Esses testes não executam handshake TLS; um futuro transporte deverá usar a
verificação TLS padrão, em recorte autorizado.

## Assinatura: perfil fixado e divergências documentais

Perfil `FIN03-HMAC-v1`: HMAC-SHA256 sobre
`id:{data.id};request-id:{x-request-id};ts:{ts};`, comparação constante,
ID com caixa preservada, `ts` em segundos e tolerância de 300 segundos.
Não altera o ID para minúsculas nem tenta outro algoritmo após falha.
Exige headers/identificadores presentes e não ambíguos, embora o SDK genérico
permita omitir componentes. Campo repetido ou query duplicada é recusado.

Referência independente: [validador oficial Python](https://github.com/mercadopago/sdk-python/blob/69bef386a973c31f3e6eecb965da0fd1ea91a886/mercadopago/webhook/validator.py),
blob `637bf357e4311ff5c2f75f1103805d6c1707d0d6`.
O código público foi comparado offline com o validador local, sem instalar SDK.

Há inconsistências a resolver com evidência na FIN-05:

- A página de notificações exemplifica `ts` com 13 dígitos e o docstring do SDK
  menciona milissegundos; o código consultado converte `ts` de segundos para
  comparar com o relógio em milissegundos. O perfil local segue esse código e
  recusa o exemplo em milissegundos. Não se declara compatibilidade operacional
  antes de observar headers reais de teste.
- O SDK atual preserva a caixa de `data.id`; não adota a regra antiga de converter
  IDs alfanuméricos para minúsculas. Vetores cobrem essa diferença.
- O guia de estados menciona o tópico de configuração `orders_v2`, enquanto a
  página de notificações apresenta query/body `type=order`. A entrada local aceita
  apenas esse formato de mensagem; a configuração da aplicação precisa ser
  confirmada, sem tratar `merchant_order` como equivalente.
- O exemplo GET mistura status `created`, detalhe `accredited` e valores
  inconsistentes entre order e pagamento. O adapter exige combinações coerentes
  e montantes exatos; não usa o exemplo como comprovante financeiro.

Esses detalhamentos não trocam Orders por Preferences nem ampliam o FIN-00.
O perfil só foi validado contra código/fixtures, não contra contas do provedor.

## Conciliação e comprovação ainda fechadas

Notificação autenticada é apenas um sinal: sua assinatura não cobre todo o body.
Valor, `status`, `live_mode` ou aplicação declarados no body não liquidam pedido.
A inbox mínima é commitada antes do retorno; processamento faz GET independente
fora de transações. Eventos duplicados, conflitantes e órfãos mantêm os mecanismos
FIN-02, agora segregados por modo/conta/aplicação/ambiente.

Para observar `processed/accredited`, exige uma única transação de pagamento com
ID PAYMENT próprio, mesmo estado/detalhe e valores `amount`, `paid_amount` e
`total_paid_amount` iguais ao material. Múltiplos pagamentos ficam indeterminados.
Order não é payment nem o identificador de outro produto.

Estados created/processing/action_required/canceled e falhas conhecidas têm
tradução conservadora; estados desconhecidos, refunded/partially_refunded e
chargeback ficam indeterminados, sem atestar completude ou executar operações.
Não transforma um estorno em cancelamento comercial nem movimenta estoque.
Fatos posteriores MOCK existentes continuam preservados pela FIN-02.

O GET documentado mostra email da pagadora, mas não estabelece seu vínculo com a
empresa compradora; também não comprova integralmente o ambiente. Não se infere
essa prova do email, do prefixo do token/ID, do body do webhook ou da configuração.
`pagadora_id` fica vazio, `completo=False` e a consulta carrega pendências de
pagadora, ambiente e completude. `last_updated_date` gera revisão de observação
em microssegundos; não é apresentada como data de liquidação ou revisão completa
de todos os fatos do provedor.

A FIN-02 conserva IDs tipados e auditoria mínima da observação potencialmente
paga, mantendo a confirmação local e os efeitos comerciais fechados. Há guardas
explícitas de conciliação/cumprimento para o modo Orders desta etapa. A fonte de
leitura financeira continua sem comprovação produtiva; MOCK/HOMOLOG não ativam
indicadores do Intelligence. A FIN-05 deverá revisar as provas antes de liberar
essa fronteira, mesmo que uma fixture contenha campos adicionais.

## Persistência, locks e recuperação

Migration `0014_checkout_pro_orders_fin03` amplia somente os checks
`fin02_tentativa_contexto_valido` e `fin02_inbox_contexto_valido`. Admite o
namespace homologado para material e notificações order; preserva o MOCK e
rejeita produção. Sem novos modelos/campos ou alteração da migration 0013,
triggers de imutabilidade e índices de unicidade.

Modo homologado exige o adapter concreto sem rede e recebedora configurada;
passar apenas uma string de modo continua bloqueado. Replay exige o mesmo
contexto/namespace. Não há entrada pública para fornecer conta, modo ou total.

Mantém locks Pedido → Obrigação → Tentativa → Despacho/Efeito. HTTP fica depois
do commit da intenção/lease, inclusive GETs e processamento de inbox. Consultas
a outro namespace são recusadas antes de consumir a lease correspondente.
O recuperador filtra por modo e, para Orders, conta/aplicação/ambiente.

Após resposta perdida, busca pela referência original em janela estável de oito
dias derivada da expiração congelada (sete antes, um depois, abaixo do limite
oficial de 30 dias). Se não houver correspondência única/completa, preserva a
incerteza e a reserva: nenhum POST automático, nova chave ou nova obrigação.
Operações fora dessa janela necessitam recuperação operacional revisada; um
resultado vazio não prova ausência de cobrança. Com ID vinculado, consulta esse
ID diretamente. Busca e GET precisam concordar sobre a identidade.

Reverter a migration com linhas homologadas exige avaliação prévia: o check
anterior rejeita essas linhas. Não apagar evidência para forçar rollback.

## Próximo marco

Na FIN-05: autorizar aplicação/contas de teste, vincular recebedora, verificar
capacidade Orders e ambiente, resolver credencial privada no servidor, confirmar
assinatura/timestamp/tópico e os campos de pagadora, estados, revisão e fatos
posteriores por evidência oficial. Só então revisar transporte e guardas; não
usar simulação como prova de homologação. FIN-04, principal, merge/deploy e
ativação de indicadores permanecem fora desta entrega.

Comandos e resultados: [EVIDENCIAS.md](EVIDENCIAS.md).
