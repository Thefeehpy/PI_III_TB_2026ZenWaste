# Contrato server-side FIN-02 → futura integração INT-03

Entrada: `FonteFinanceiraPersistida().ler(empresa_id=..., perspectiva=...,
pedidos_ids=(...))`, em `pedidos/pagamentos/consultas.py`.
Perspectivas: `comprador` / `vendedor`, conforme PR #38. O chamador é um serviço
autorizado do servidor: deve obter a empresa autenticada, sem aceitar identidade
arbitrária do navegador. A fonte restringe por pagadora/recebedora congeladas e
pelos pedidos solicitados. Não é endpoint, não agrega empresas e não habilita a INT-03.

Todas as tabelas da leitura usam uma transação `REPEATABLE READ READ ONLY`, iniciada
antes da primeira consulta. A função exige ser chamada fora de uma transação
preexistente. A integração futura deve revisar também a consistência entre o
snapshot financeiro e a leitura comercial da INT-03; eles não foram unidos nesta entrega.

| Campo de `EvidenciaLeitura` | Campo de `EvidenciaFinanceira` (#38) / significado |
|---|---|
| `fato` | Mesmo DTO `FatoFinanceiroConfirmado` da FIN-01: correlação, finalidade MATERIAL, moeda BRL, valor, recurso e proveniência. |
| `pagadora_id` | Parte compradora congelada na obrigação. Recebedora consta na correlação e snapshot. |
| `producao_comprovada` | Sempre `False`: a FIN-02 somente grava MOCK, não comprovação produtiva. |
| `comprovacao_ref` | Referência auditável `fin02:mock:<registro>`, sem significado de comprovante real. |
| `snapshot_comercial_sha256` | SHA-256 da versão `zw-int-snapshot-v1`; validado na leitura. |
| `conciliacao` | Estado FIN-01, fechado para divergência de snapshot ou cumprimento pendente/falho/excepcional. |
| `eventos_completos` | Checkpoint explícito completo, sem inbox pendente no namespace nem despacho pendente, abrangendo todos os posteriores já conhecidos. |
| `fatos_posteriores` | Tupla dos fatos aceitos e imutáveis, inclusive refund/chargeback; nunca removidos por resposta antiga. |
| `revisao` | Digest da revisão de registros, checkpoint, pendências, efeito, conciliação e digest comercial, no mesmo snapshot. Comparar por igualdade; não é número crescente. |
| `efeito_comercial`, `snapshot_versao` | Metadados adicionais FIN-02; a ponte futura deve mapear explicitamente os nove campos anteriores. |

Uma obrigação pode expor duas confirmações conflitantes de tentativas distintas.
A integração não deve escolher silenciosamente uma delas. Ausência de confirmação
FIN-02 não produz evidência: o legado desconhecido não passa a ser produtivo por estar pago.

## Digest comercial

JSON UTF-8, `sort_keys=True`, `ensure_ascii=False`, separadores `(',', ':')`, sem
espaços extras. Campos exatos: `id`, `compradora_id`, `vendedora_id`, `quantidade`,
`preco_unitario`, `valor_material`, `categoria`, `material`, `unidade`, `regiao`,
`qualidade`. IDs são strings; decimais usam formato fixo removendo zeros fracionários
finais (`10.000 → "10"`, `2.50 → "2.5"`); região/qualidade são `null` quando ausentes.
Não se infere qualidade ou região de texto livre.

A fonte compara o hash do JSON, o snapshot/hash do pedido, partes atuais e snapshot
recalculado dos campos comerciais. A ponte futura deve recalcular com o objeto
comercial da INT-03 e exigir igualdade com este digest. O digest de contexto
financeiro da FIN-01 permanece separado e preserva seus vetores legados.

## Revisão e completude

O adapter fake fornece revisão positiva monotônica de consulta e afirmação explícita
de completude naquela revisão, não no corpo do webhook. Revisão antiga não substitui
checkpoint novo; mesma revisão com observação/posteriores divergentes gera conflito.
Fatos já conhecidos não podem desaparecer de uma resposta posterior. Inbox órfão,
divergente ou ainda pendente no mesmo namespace fecha a completude conservadoramente.
Uma nova pendência muda a revisão da evidência, mesmo sem novo fato aceito.

`ConsultaAdapter.pagadora_id` é uma parte observada pela consulta do adapter,
obrigatória na conciliação e conferida com a obrigação. Não pode ser preenchida
por confiança no body de notificação. No fake vem do registro durável externo da
sessão; a revisão de um adapter real deverá provar como obtém as partes da fonte.

`eventos_completos=True` não comprova produção, entrega, inexistência de eventos
futuros ou quitação de frete. A política da INT-03 deve continuar exigindo pagamento
real comprovado, conciliação regular, snapshot igual, ausência de estorno/contestação
e recebimento comercial integral. Esta entrega não altera essa política.
