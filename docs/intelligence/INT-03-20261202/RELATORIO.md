# INT-03 — Indicadores internos por empresa

Agente `codex-greis-win01`. Implementação do plano aprovado pelo operador em 02/12/2026. Revisão orientada por ECO-03 para pagamentos, isolamento e contratos; sem afirmar alteração automática de modelo.

## Base e coordenação

- Base compartilhada reconfirmada: `backend-pg` em `019f25ea886fdfca26a744026185f9bca6b023b8`.
- Base desta branch: INT-01, `b1672c9d9d271e922cbb875b68a5489f0ad0564f`, aprovada como dependência. O motor não foi copiado ou alterado.
- Branch própria: `feature/intelligence-indicadores-internos-greis-20261202`. PR inicialmente empilhado sobre `feature/intelligence-motor-dominio-greis-20261201`. Após integração autorizada da INT-01, revisar/ajustar o destino para `backend-pg`. Nenhum merge nesta entrega.
- Claim `INT-03-20261202`, publicada antes das edições em `5b18e695a7e9d5b87eff909fe5a7e3bfb3fcabc0`: `backend/mercado`, `tests/mercado`, `docs/intelligence`, `api/contracts/mercado`, `api/contracts/pagamentos`.
- Preflight: contexto oficial `origin/main` em `354b7037e9d861b16c5bd4d12ef3a09d83e3741c`; claim MTR-HOM-02-EXEC de outro agente preservada, sem conflito.
- PRs 36 (INT-01) e 37 (INT-02) reconfirmados abertos/em rascunho. A INT-02 não foi incorporada. FIN-01/6489111 é ancestral da base; FIN-02 não foi localizada como entrega/branch no recorte consultado.

## Resultado e condição de funcionamento

Dois GETs novos de indicadores/histórico autenticados, com compras e vendas separadas, consultas por empresa, paginação, identificadores assinados e cálculo pelo motor `zw-intelligence-v1`. Endpoints e sugestões legados mantidos.

**A fonte financeira padrão permanece indisponível.** O banco/modelos legados de TentativaPagamento/EventoWebhook não registram evidência suficiente de produção real, completude de estornos/contestações e snapshot comercial conciliado. `status=paid`, nome do provedor, ausência de prefixo sandbox ou uma instância em memória da FIN-01 não comprovam pagamento real.

Por isso a API devolve `situacao=aguardando_evidencia_financeira`, `limitacoes=[DEPENDENCIA_FIN02, SEM_FALLBACK_PARA_DADOS_DEMONSTRATIVOS]`, `resultados=[]`, `proximo_cursor=null`. Isso é uma dependência explícita, não prova de inexistência de negócios reais no banco principal, que não foi acessado. Nenhum dado real legado é promovido a elegível.

A porta `FonteFinanceira` só pode ser fornecida por implementação de servidor revisada, que leia evidência persistida da FIN-02 no mesmo snapshot PostgreSQL. A entrega não implementa essa persistência, não chama PSP e não oferece flag/configuração HTTP ou de ambiente para liberar produção. Fixtures usam uma fonte fictícia por injeção exclusiva dos testes; não são evidência de pagamento real.

## Contrato financeiro e elegibilidade `zw-int-elegibilidade-v1`

`EvidenciaFinanceira` reutiliza os DTOs e a função de elegibilidade da FIN-01. Exige: fato confirmado MATERIAL; referência/tentativa/pedido; pagadora/compradora e recebedora/vendedora corretas; BRL; produção comprovada por fonte confiável com referência de evidência; revisão; snapshot comercial SHA-256 correspondente; conciliação regular; completude dos fatos posteriores.

O hash comercial cobre partes, pedido, quantidade, preço unitário, valor do material, categoria/material, unidade e dimensões estruturadas. Decimal é serializado sem float e sem diferença por zeros à direita. A porta futura precisa produzir esse mesmo contrato, atestar a comprovação independentemente do DTO e retornar o estado vigente, não várias revisões concorrentes arbitrárias.

| Regra | Tratamento |
|---|---|
| Pago real comprovado e recebimento integral completo | Uma operação por pedido e perspectiva |
| Pagamento pendente, sandbox, demo, homologação ou origem desconhecida | Inelegível |
| Cancelado, cancelamento solicitado ou conciliação pendente | Inelegível |
| Estorno parcial/integral ou chargeback confirmado | Excluir a operação inteira; não dividir estorno pela quantidade para inventar preço |
| Replays iguais | Sem dupla contagem; sem mudança do digest |
| Evidências ou remessas conflitantes | Não escolher uma versão favorável arbitrariamente |
| Recebimento parcial, pendente, com ressalva ou por outra parte | Inelegível |
| Total de remessas incompatível com o pedido | Inelegível |
| Divergência somente do custo de frete/CT-e | Não reprecifica nem impede por si só um material recebido e comprovado |

Não há reinclusão automática após estorno/contestação: a FIN-01 não fornece um contrato persistido de resolução e a INT-03 não o fabrica. Uma política de resolução/reinclusão exige contrato posterior revisado. Recebimento com ressalva também não é regularizado pela simples alteração de um estado logístico.

## Recebimento, preço e referência temporal

O adaptador lê ConfirmacaoEntrega da compradora, vinculada ao pedido/remessa e às mesmas partes. Exige `completo`, sem ressalva, com data válida; soma exatamente as quantidades das remessas ativas após normalização compatível. Remessas canceladas sem recebimento não contam; cancelamento com recebimento contraditório é recusado. Uma remessa pendente impede afirmar conclusão integral. Retirada própria sem confirmação comercial registrada permanece inelegível. Aviso de entrega da transportadora, agendamento, retirada, CT-e ou baixa MTR não substituem o recebimento.

O preço vem de `Pedido.preco_unitario` e a quantidade de `Pedido.quantidade`, não do anúncio atual. No fluxo com cotação, **Pedido.valor_total inclui frete**; o adaptador usa `TransportePedido.valor_material`. Sem discriminação desse valor, o pedido quote não recebe uma separação estimada. No fluxo sem cotação, o total material registrado precisa corresponder ao cálculo financeiro e à evidência MATERIAL. Nunca incorpora frete, taxas ou serviços no preço do resíduo.

Conclusão = máximo entre confirmação financeira comprovada e último recebimento necessário à quantidade integral. `pago_em` continua sendo um fato distinto e precisa estar presente/válido; não determina sozinho a data estatística. A análise usa janelas 30/30 dias completos, histórico de 90 dias, America/Sao_Paulo, precisão interna e limites da INT-01. Alterações posteriores/estornos retiram a negociação de sua janela original na consulta atual; não se oferece reconstrução contábil “como se sabia naquela data”.

Categoria/material, moeda, unidade, empresa, perspectiva e dimensões distinguem grupos. Não há inferência de região a partir de endereço livre nem qualidade a partir de descrição. **Sem qualidade/região estruturadas, o motor retorna `nao_comparavel` e métricas monetárias indisponíveis**, mantendo a limitação explícita. A base legada não registra essas dimensões de forma suficiente; nenhuma migration comercial foi criada para supri-las.

## Segurança e consistência

Autenticação por `exigir_empresa`, restrita à empresa ativa. Filtros ORM são aplicados antes da agregação. Compras usam a compradora do pedido; vendas exigem empresa atual do produto e vínculo de vendedora na remessa, posteriormente conferidos contra a evidência financeira. Uma troca de titularidade do produto não concede vendas anteriores ao novo titular. Discrepâncias de titularidade permanecem inelegíveis.

Cada GET usa transação PostgreSQL `REPEATABLE READ, READ ONLY`, definida antes da autenticação e da primeira leitura. Uma escrita acidental falha e é revertida. Sem cache compartilhado, HTTP externo, geração IA ou efeitos comerciais. A API exporta apenas agregados; não inclui IDs de pedidos/pagamentos, contrapartes, assinaturas, recebedores ou referências de produção. Até a leitura SQL de remessas evita carregar nomes e imagens de assinatura.

Série assinada por empresa/perspectiva/grupo/política; cursor por empresa/perspectiva/digest/offset. Assinatura não é criptografia e não substitui autenticação. Mudança dos fatos/revisões ou do corte diário invalida cursor (409). Replays não alteram digest. Limites: 50 grupos por página, 100 grupos por consulta, 5000 pedidos e 20000 remessas por empresa. Excesso causa indisponibilidade, nunca estatística sobre truncamento silencioso. Pedidos não são limitados pela data do pagamento, pois um pagamento antigo pode ter recebimento recente.

## Contratos HTTP

| Operação | Parâmetros e resposta |
|---|---|
| `GET /api/market/intelligence/` | `origem=interno`, `perspectiva=comprador/vendedor` (padrão comprador), `limit=1..50` (padrão 20), `cursor` assinado. Envelope com método, política, janelas, referência temporal, situação, limitações, digest, resultados e próximo cursor |
| `GET /api/market/intelligence/series/{serie_id}/history/` | `origem=interno`, mesma perspectiva da série. Até 90 pontos diários do motor; gaps sem preço artificial |

Sucesso 200; sem autenticação/empresa ativa 401; parâmetros desconhecidos/repetidos, benchmark, identidade empresarial fornecida pelo cliente ou limite inválido 400; série inválida/alheia/fora da perspectiva 404; cursor de snapshot antigo 409; falha de leitura/contrato ou limite de recursos 503 `CONSULTA_INDISPONIVEL`. POST não é oferecido (405). Decimal é string; nenhum valor monetário convertido em float. Outliers são contagens, sem lista de operações individuais.

## Limites e próxima integração

Sem modelos, migrations ou dependências novos. Nenhuma alteração em pedidos/financeiro, fretes, MTR, frontend, permissões globais ou regras da INT-02. Pink permanece bloqueado por licença e conversão externa exige calendário validado. INT-04/INT-05 não iniciadas.

Depois da revisão: integrar INT-01 mediante autorização própria, revisar a porta FIN-02 com evidências persistidas e definir dimensões comerciais estruturadas antes de prometer indicadores reais completos. Não habilitar produção por edição de booleano ou preenchimento artificial de legado. Resultados e reprodução: [EVIDENCIAS.md](EVIDENCIAS.md).
