# FIN-02 — persistência e recuperação financeira MOCK

Agente: `codex-greis-win01`. Base: `backend-pg` em
`019f25ea886fdfca26a744026185f9bca6b023b8`, com FIN-01
`6489111fadc59fc5f3dd2995f3baa1e1a5a0534f` ancestral.
Branch: `feature/fin-02-persistencia-greis-20261202`.
Claim: `FIN-02-20261202`, publicada pelo Super Brain antes das edições.
Modelagem, migration, cluster descartável e efeitos comerciais foram aprovados
pelo operador após apresentação do plano técnico.

## Resultado e limites

A entrega acrescenta serviços internos para gravar intenção, despachar com lease,
persistir inbox, consultar o adapter, conciliar fatos e aplicar o material em uma
transação comercial separada. Há um recuperador de lotes limitado, chamado pelo
servidor com adapter MOCK injetado; nenhum job foi ativado. Não há nova rota pública,
alteração de checkout ou frontend, adapter real, cobrança, estorno executado, OAuth,
Split, ativação de indicador, alteração de MTR/ESG, merge ou deploy.

O fake durável fica exclusivamente nos testes, em armazenamento SQLite separado
do PostgreSQL da aplicação. Ele serve para provar que perder o processo da aplicação
não apaga a sessão no provedor fictício. Não representa homologação de um PSP real.
Os contratos puros e os vetores de digest da FIN-01 permanecem intactos.

## Modelagem e compatibilidade

`pedidos.0013_persistencia_fin02` acrescenta campos a `Pedido`,
`TentativaPagamento` e `EventoWebhook`, além de cinco modelos:

| Modelo | Responsabilidade |
|---|---|
| `ObrigacaoPagamento` | Pedido/finalidade, partes, centavos BRL e snapshot versionado; contador de revisões. |
| `RecursoPagamento` | Vínculo tipado da tentativa com sessão/order/preference/payment/refund/chargeback. |
| `DespachoPagamento` | Outbox de criar/cancelar, tentativas, lease, próxima execução e erro sanitizado. |
| `RegistroFinanceiro` | Histórico imutável de observação, confirmação, posterior, checkpoint e auditoria. |
| `EfeitoComercialPagamento` | Recibo único por obrigação, confirmação e movimentação de estoque. |

Referências e PKs legadas são preservadas. Não se infere proveniência de método,
status `paid`, referência textual ou configuração atual: o legado recebe
`desconhecido`, sem obrigação FIN-02. Uma tentativa legada impede converter o pedido
para o novo despacho. Os serviços antigos rejeitam pedidos FIN-02 e não expiram
suas reservas protegidas. O índice antigo de webhook continua cobrindo os eventos
legados; o índice FIN-02 acrescenta ambiente, conta, aplicação e tópico.

Constraints garantem obrigação única por pedido/finalidade, uma tentativa ocupante
por obrigação, referência e chave idempotente únicas no namespace, recurso único
por namespace/tipo/ID, registro idempotente, despacho único por operação e recibo
comercial único. `referencia_provedor` mantém seu significado legado; recursos
tipados usam sua própria tabela. Triggers PostgreSQL protegem snapshots,
contextos, vínculos e registros contra reescrita. O helper SQL da migration é
congelado em `pedidos/migrations/_fin02_sql.py`.

## Commits, locks e recuperação

1. A intenção congela partes, finalidade, montante, referência externa, chave,
   recebedor/aplicação, modo/ambiente e expiração original. Grava outbox e proteção
   da reserva no mesmo commit. Não chama o adapter.
2. O worker grava lease de 60 segundos e número da tentativa antes da chamada.
   Todas as chamadas ao adapter ocorrem fora de `atomic` e de locks. Em incerteza,
   a recuperação consulta a referência original. Reenvio da mesma intenção só é
   permitido pelo contrato explícito de idempotência do fake, com chave/contexto
   originais. Não se abre nova tentativa durante a incerteza.
3. A consulta validada grava observação, confirmação e checkpoint em commit próprio.
   Notificação é somente um sinal para consulta independente: o inbox já precisa
   estar commitado antes de ACK. Duplicatas não reaplicam efeitos. ID com conteúdo
   distinto fica divergente; órfãos continuam duráveis e reprocessáveis.
4. O cumprimento bloqueia e revalida reserva, partes ativas, oferta, saldo, snapshot
   e condições comerciais. Pedido, reserva, anúncio, saída e recibo são atômicos.
   Falha faz rollback dessa baixa, preservando o fato financeiro anterior. Um novo
   processamento reutiliza a mesma confirmação e o mesmo recibo.

Ordem de locks da escrita financeira: `Pedido → Obrigacao → Tentativa → Despacho`
ou `Efeito`; no cumprimento segue `Produto → Anuncio → Reserva`, conforme o helper
de estoque existente. O inbox tem locks curtos próprios, liberados antes de acessar
a escrita financeira, sem manter lock do evento durante a consulta ao adapter.

Há no máximo três tentativas automáticas por despacho/inbox/efeito; despacho usa
backoff exponencial limitado a 60 segundos. Lease expirada pode ser recuperada.
Após o limite, divergência ou conflito, exige revisão operacional: não há ferramenta
de resolução manual nem autorização para liberar estoque/compensar valores nesta
entrega. Enquanto o resultado puder ter sido financeiro, a reserva continua protegida
sem estender sua expiração comercial. Isso evita revender material durante incerteza,
mas pode exigir tratamento operacional de reservas retidas.

Intenção nunca enviada pode expirar/cancelar localmente, sem criar sessão. Após envio,
somente rejeição/cancelamento/expiração regular e sem confirmação liberam a ocupação.
Nova tentativa após rejeição usa outra chave e o prazo original. Confirmação antiga
concorrente com nova tentativa gera conflito, sem segundo cumprimento automático.
Confirmação tardia ou após intenção de cancelar preserva o dinheiro observado e uma
exceção comercial; não renova reserva nem recria estoque. Estornos/contestações são
fatos posteriores observados, sem comando de reembolso ou restauração de estoque.

## Material, frete e Intelligence

Material é `calcular_material_centavos(quantidade, preco_unitario)` da FIN-01.
Em cotação, também deve coincidir com `TransportePedido.valor_material`; o total
do pedido pode incluir frete e não é usado como pagamento de material.
Pagamento de frete não é despachado nesta entrega. A baixa material em cotação não
contrata transporte, aprova cotação, cria MTR ou marca o total combinado como pago.
`material_cumprido` exclui o próprio compromisso do cálculo de estoque, evitando
dupla retenção após a saída. Em retirada, a baixa bem-sucedida marca o pedido pago.

O [contrato de leitura](CONTRATO_LEITURA.md) entrega evidência financeira em snapshot
único. PR #38 é referência de contrato, sem incorporar código pendente ou ligar os
módulos. MOCK sempre tem `producao_comprovada=False`. Recebimento comercial integral
continua obrigatório e independente na INT-03. Completude é relativa à revisão
consultada e aos fatos locais; não afirma ausência de eventos futuros.

## Validação

Comandos, ambiente, matriz selecionada e resultados finais em [EVIDENCIAS.md](EVIDENCIAS.md).
O cluster independente foi identificado antes de configurar o Django; nenhuma
conexão, migration ou consulta foi realizada no banco principal. Produção exige
aprovação e revisão próprias, inclusive migração, adapter autenticado, garantias de
consulta/completude da fonte e decisões de compensação/reserva.
