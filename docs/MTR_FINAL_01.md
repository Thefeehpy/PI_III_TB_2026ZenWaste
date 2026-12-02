# MTR-FINAL-01 — Entrega para revisão

## Validação por ambiente

| Ambiente | Evidência |
|---|---|
| Acadêmico e integração local | PostgreSQL descartável, pagamento sandbox, transporte falso, navegador com o frontend compilado e testes de autorização e isolamento. O teste da jornada comercial usa uma fixture de emissão para exercitar as etapas posteriores ao despacho. |
| SIGOR HML | Emissão única da intenção independente, PDF privado validado e consulta conferida foram comprovados nas etapas anteriores. O resultado da API14 consta no handoff operacional MTR-HOM-04-EXEC. |
| Produção | Depende de aceitação, credenciais, permissões, ambiente e janela de operação próprios. O modo de ensaio é restrito ao PostgreSQL isolado e HML. |

## Operação no ZenWaste

Use a fila de MTRs para separar cargas, rascunhos e histórico. A busca e os filtros por atualização, situação e operação são aplicados antes da paginação. O detalhe acompanha revisão, emissão, documento, transporte e recebimento. O link para o frete abre entrega e confirmação comercial. O recebimento ambiental independente permanece na sessão assistida do destinador.

A confirmação do recebimento ambiental e a evidência de destinação final têm responsabilidades e dados próprios. O contrato proposto de leitura ambiental define origem, elegibilidade e deduplicação para ESG e Inteligência de Mercado. A aceitação do contrato pelos consumidores e a exposição de um endpoint ficam para integração dedicada.

## Runbooks

- [Recebimento independente e tratamento de resultado incerto](MTR_HOM_04_RECEBIMENTO.md)
- [Jornada comercial e dependências do sandbox](MTR_HOM_05_JORNADA.md)
- [Consulta e disponibilização do PDF privado](MTR_HOM_03_DOCUMENTO_CONSULTA.md)
- [Projeção ambiental proposta](MTR_CONTRATO_LEITURA_ESG.md)

A diferença desta sprint começa no checkpoint MTR-HOM-03. A proposta de revisão contra backend-pg inclui a série MTR anterior ainda não integrada. A próxima decisão operacional para a jornada comercial conectada é conferir cenário comercial próprio, participantes, dados de carga e autorização específica da nova intenção.
