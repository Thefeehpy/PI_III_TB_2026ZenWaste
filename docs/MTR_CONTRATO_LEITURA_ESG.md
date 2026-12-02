# Contrato proposto de leitura ambiental do MTR

Este contrato orienta ESG e Inteligência de Mercado. A primeira versão será acordada com os consumidores antes de publicar um endpoint. O fluxo mínimo é empresarial e somente leitura. Indicadores agregados podem usar uma projeção própria depois de confirmar as regras de escopo e privacidade.

| Campo | Origem e semântica |
|---|---|
| Identificador da operação | UUID estável da intenção. A chave de deduplicação combina ambiente, empresa e intenção. A referência externa é auxiliar. |
| Resíduo | Categoria e código da classificação revisada. Ausência de classificação é pendência. |
| Massa | Decimal em texto e código da unidade. Preservar a unidade declarada e, quando verificada, a equivalência exata do retorno. |
| Tratamento declarado | Código e descrição aprovados na revisão. Descreve a intenção ambiental. |
| Estado do manifesto | Rascunho, revisado, preparado, confirmado, rejeitado ou inconclusivo. Expor a origem do estado e manter emissão separada de recebimento. |
| Estado do recebimento | Pendente, confirmado ou inconclusivo. O evento exige autoridade destinadora e tem data independente da entrega comercial. |
| Evidências | Disponibilidade de PDF validado, consulta conferida, recebimento confirmado e comprovação de destinação quando houver. Entregar metadados mínimos a consumidores, com acesso ao documento restrito aos participantes. |
| Ambiente e origem | Produção, homologação ou simulação, com indicação explícita de ensaio e origem ou aptidão simuladas. Dados anteriores sem comprovação ficam inelegíveis para indicadores reais. |
| Datas | Revisão, emissão, recebimento ambiental e última atualização, quando comprovadas. Instantes em UTC e distinção entre evento declarado e ingestão. |

## Elegibilidade e deduplicação

ESG deve excluir homologação, ensaio e simulação de indicadores de massa real, inclusive quando houver número nacional, PDF ou recebimento confirmado no SIGOR HML. Emissão e recebimento descrevem etapas distintas e não classificam o material como reciclado. A comprovação de reciclagem exige evidência própria da destinação final e critérios acordados com o domínio ESG. Inteligência de Mercado deve aplicar a mesma origem e elegibilidade ou usar dados de ensaio em uma visão de teste separada. Reprocessamentos atualizam a operação pela chave estável e conservam o histórico, sem somar a mesma massa por evento.

Na entrega da sprint o efeito é documental. O esquema, o acesso interempresas e a atribuição de indicadores permanecem sujeitos à revisão dos agentes consumidores.
