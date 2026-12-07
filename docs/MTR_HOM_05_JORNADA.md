# MTR-HOM-05 — Jornada comercial de homologação

## Contratos exercitados

A compradora cria o pedido de um anúncio e solicita cotação. A vendedora confirma a carga necessária à cotação. A compradora seleciona a proposta e confirma o total antes de pagar no sandbox. A confirmação do pagamento contrata o frete, movimenta o estoque e abre um único rascunho MTR. Preparação, revisão e emissão integram o contexto do pedido com as identidades ambientais verificadas.

Documento, retirada, entrega e confirmação comercial seguem as permissões existentes. O PDF é acessível aos participantes da operação. Recebimento ambiental exige destinadora, autoridade individual e entrega comercial confirmada. O transporte falso de API14 exercita o cliente e permite verificar a idempotência e a conservação de pedido, estoque e PDF.

## Limites de homologação

A evidência da jornada usa empresas e documentos sintéticos, pagamento sandbox e transporte governamental falso. A preparação da fixture de emissão no teste permite exercitar as condições posteriores do contrato comercial. Uma jornada comercial conectada precisa de operação própria, identidades ambientais separadas e autorização SIGOR específica. O manifesto independente continua associado à sua operação de ensaio.

O handoff financeiro FIN-01-INT delimita as dependências. O exercício usa os contratos legados integrados de sandbox e frete. Provedor real, conciliação financeira e repasse permanecem no escopo financeiro.

## Quantidade e unidade

A quantidade do frete é uma sugestão comercial. A unidade do SIGOR deve ser escolhida no catálogo e a quantidade ambiental deve ser confirmada na própria unidade. O backend compara os valores como decimais, com os códigos HML 1 (unidade), 2 (kg), 3 (t), 20 (m³) e 21 (L). As equivalências são exatas dentro da mesma dimensão física. Por exemplo, 1 kg equivale a 0,001 t e diverge de 1 t. A massa também precisa respeitar o peso declarado do frete quando disponível.

Uma diferença de quantidade, dimensão, capacidade ou equivalência desconhecida exige justificativa e confirmação explícita para registrar a revisão. A preparação de homologação e o despacho continuam bloqueados até a regularização dos dados de origem e a revisão da remessa. Antes de existir uma intenção, **Reabrir revisão para regularizar quantidade** volta ao preenchimento e preserva o snapshot anterior. A confirmação da divergência não altera quantidade contratada, estoque ou capacidade.

## Conferência comercial pela API20

Após emissão HML confirmada com número nacional, o operador do snapshot pode usar **Conferir manifesto no SIGOR HML** na etapa **Emissão e documento**. A ação pede confirmação, usa autenticação individual e compara a referência devolvida, o número, os participantes e o resíduo com o manifesto original. O resultado pode ser pendente, conferido ou inconclusivo. A consulta grava um evento auditável e preserva emissão, PDF e tentativa API10. Uma conferência já confirmada pode ser reaproveitada, após revalidar o escopo de leitura.

Uma execução conectada futura exige a identidade do PostgreSQL isolado e uma autorização humana para a leitura do manifesto, além da conta geradora HML confirmada para o operador. A configuração privada só deve ser preparada após essa autorização:

- `MTR_SIGOR_OPERACOES_LEITURA` admite `conferir-manifesto-comercial` no arquivo privado. `MTR_SIGOR_REDE_LEITURA_AUTORIZADA` é a liberação de transporte consultivo.
- `MTR_SIGOR_CONFERENCIAS_COMERCIAIS` é indexado pelo UUID da intenção. O registro contém `empresa_id`, `operador_id`, `usuario_id`, `referencia`, `numero_nacional`, `snapshot_sha256`, `payload_sha256`, `unidade`, `gerador_cnpj`, `credencial_ref` e `valido_ate` em ISO 8601 com fuso. Use os valores do manifesto confirmado e da conta conferida. A referência da credencial identifica uma configuração privada, sem incluir a credencial.
- A conferência comercial é distinta da reconciliação de uma emissão indeterminada. Uma resposta API20 sem referência verificável permanece inconclusiva. A recuperação do PDF continua no fluxo privado da API11.

## Cadastros para o próximo ensaio pela interface

O piloto independente usa vínculos próprios. Para o cenário comercial, selecione um pedido pago em sandbox com frete contratado e registre a unidade da vendedora como geradora e a unidade da transportadora contratada, ambas com evidência vigente. Registre a unidade da destinadora licenciada para o cenário e a evidência correspondente. Confira a habilitação pessoal do operador da geradora. A compradora só pode exercer o papel de destinadora quando tiver o vínculo ambiental apropriado.

Prepare capturas HML verificadas de resíduos, unidades de medida, estados físicos, classes, tratamentos e acondicionamentos, além das relações classe por resíduo e acondicionamento por estado para os códigos escolhidos. A referência de resíduos versionada deve ser incorporada e verificada antes de aparecer no seletor. Registre a evidência de classificação e tratamento para a remessa.

No runtime isolado, confira o mapeamento da conta geradora em `MTR_SIGOR_CONTAS` para empresa, CNPJ, unidade, operador e referência privada. A autorização específica de emissão e as liberações de API10, API11 e API20 seguem seus respectivos escopos. O mapeamento destinador em `MTR_SIGOR_CONTAS_RECEBIMENTO` pertence à etapa posterior de recebimento ambiental.
