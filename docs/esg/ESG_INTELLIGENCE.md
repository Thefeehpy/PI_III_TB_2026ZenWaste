# ESG Intelligence — primeira etapa

## Escopo

A API existente `/api/esg/relatorio/` mantém seus campos e acrescenta `analise`. O motor `BackEnd/esg/motor.py` calcula somente a partir de declarações já filtradas pela empresa autenticada. O filtro opcional `produto` restringe o período atual e o anterior sem expor dados de outras empresas. Nenhuma operação financeira, frete ou MTR é alterada. A página conserva cadastro, edição, exclusão, filtros, CSV e impressão existentes.

Esta etapa é parcial. Não implementa um catálogo validado de fatores, metas persistidas, snapshots, integração financeira comprovada, evidências de destinação, indicadores sociais ou comprovação de conformidade. As dimensões e indicadores sem base são apresentados como indisponíveis. O número de entregas legado continua acessível, mas não integra os novos indicadores como prova de destinação ou de operação produtiva.

## Metodologia `zenwaste-declaracoes-v1`

| Indicador | Definição e unidade | Inclusão e limite |
|---|---|---|
| Reaproveitamento declarado | Soma da quantidade em kg dos registros no período | Declaração não é comprovação de tratamento; não representa todo o resíduo gerado. |
| Emissões evitadas | Soma de kg de material × fator em kg CO₂e/kg | Somente registros com fator e fonte declarada. Estimativa parcial, não subtrair do inventário corporativo. |
| Emissões de transporte | Soma de toneladas × km × fator em kg CO₂e/t.km | Somente distância, fator e fonte presentes. Não representa todo o transporte. |
| Cobertura | Registros com cálculo e fonte ÷ total de registros × 100 | Sem registros, percentual indisponível. Não comprova a qualidade da fonte. |
| Evolução | Massa declarada por mês, em kg | Mês da data declarada; meses sem registro não são preenchidos artificialmente. |
| Comparação | Diferença de massa declarada contra período anterior de igual duração | Exige duas datas; se a base anterior é zero, variação percentual indisponível. |

Duplicatas potenciais são sinalizadas quando produto, data, quantidade, destino e referência coincidem, mas não são removidas: a coincidência não prova duplicação. Referências textuais e fatores são fornecidos pela empresa e não verificados. Os dados permanecem sujeitos a alterações e exclusões, portanto esta versão não garante reprodução histórica dos relatórios.

A massa entregue, a massa comercializada, o MTR emitido e a declaração de reaproveitamento têm significados distintos e não são somados como se fossem destinação comprovada. O filtro de produto não é aplicado aos dados legados de entrega, e a interface os oculta quando ele está ativo. Dados sem procedência produtiva não se tornam dados reais apenas pelo estado do pedido. Não há taxa de circularidade sem um denominador apropriado.

## Referências metodológicas

As referências abaixo orientam a análise; não representam certificação, aderência integral ou aprovação automática de fatores.

- [GRI 306: Waste 2020](https://www.globalreporting.org/publications/documents/english/gri-306-waste-2020/).
- [GHG Protocol: distinção entre inventário e emissões evitadas](https://ghgprotocol.org/blog/inventory-and-project-accounting).
- [Inventário Nacional: dados de atividade, fatores e representatividade](https://www.gov.br/mma/pt-br/composicao/smc/dgov/cim/grupos-tecnicos-gts/gt-inventario/documentos/cartilha-inventario-nacional.pdf).

## Dependências e próximos passos

- FIN-02 e contratos revisados são necessários para identificar valores reais comprovados, estornos e cancelamentos; `paid` isoladamente não é prova.
- Há evoluções de MTR/SIGOR integradas em `backend-pg`, mas o contrato de leitura para ESG permanece proposto e não é consumido por esta entrega. Homologação não é produção; emissão e recebimento não comprovam tratamento final.
- Evoluir o catálogo de fatores com fonte, ano, unidade, região e limites após validar licença e aplicabilidade. Não incorporar fatores inventados.
- Discutir modelo aditivo e autorização apropriada para metas, evidências e snapshots. Usar migrations somente em PostgreSQL descartável até autorização para outro ambiente.
- A análise Gemini é opcional e desativada por padrão. `ZENWASTE_ESG_GEMINI_AUTORIZADO=true` deve ser configurado somente após autorização para chamadas externas e configuração adequada do provedor. A pergunta livre é classificada localmente; somente o tópico e os identificadores permitidos são enviados. O provedor escolhe códigos; frases e números vêm de regras locais, e códigos fora da lista são rejeitados. Há cache por empresa, recorte e fingerprint por 15 minutos e limite de uma solicitação não armazenada por minuto e empresa. O cache padrão em memória limita por processo, não constitui controle distribuído de custos: configure e valide cache compartilhado antes de ativar em múltiplos processos. Falhas e dados insuficientes não bloqueiam o relatório. Não houve chamadas reais de IA nesta etapa.
