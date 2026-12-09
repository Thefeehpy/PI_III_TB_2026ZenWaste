# MTR de retirada propria e fichas ambientais

## Pedido e remessa

Compras `pickup`, pagas, com coleta aprovada e sem cancelamento solicitado entram em **MTR > Cargas pendentes**, inclusive compras anteriores a esta entrega. A consulta nao modifica pedidos. A acao **Preparar MTR da retirada** executa `POST /api/mtr/pedidos/{id}/preparar-retirada/` com corpo vazio e `Idempotency-Key` UUID.

O comando exige a empresa vendedora, bloqueia empresa/pedido e reaproveita a remessa existente ou cria uma remessa `Frete.modalidade=retirada_cliente`, sem cotacao, contratacao, transportadora comercial ou valor de frete. Uma repeticao nao cria outro manifesto. Pedidos com remessas ambiguas ou canceladas exigem conferencia, sem criar alternativas.

A remessa preserva pedido, material, quantidade/unidade, endereco de origem e data prevista. O destino continua pendente quando nao consta do pedido. O MTR inicia para homologacao, sem a marca de simulacao local. Geradora vem da vendedora; retirada pela compradora sugere seu CNPJ no transportador, exigindo confirmacao de unidade e habilitacao. A destinadora nao e inferida da compra. Nenhuma habilitacao ambiental e concedida automaticamente.

Os guards validam pagamento, aprovacao da coleta, cancelamento e correspondencia do transportador na revisao, preparacao e envio. Identificadores, snapshot e tentativa unica continuam protegidos. Os fluxos existentes de cotacao de frete e de MTR independente permanecem disponiveis.

## Fichas por empresa

A migration `0014_ficharesiduomtr` cria uma tabela nova, sem reescrever os pedidos ou manifestos existentes. Fichas sao isoladas por empresa, com nome unico por empresa. Nenhuma classificacao e inventada a partir do titulo do anuncio.

- `GET /api/mtr/fichas-residuos/`: lista fichas da sessao empresarial.
- `POST /api/mtr/fichas-residuos/`: `{rascunho_id, versao, nome}`, com `Idempotency-Key`. Usa os dados ja salvos do MTR da empresa, verifica versao, codigo do catalogo de referencia, codigos auxiliares, descricoes, fonte e evidencia da classificacao. Fixtures de simulacao sao recusadas. Salvar com mesmo nome atualiza a ficha sem alterar manifestos anteriores.
- Copia apenas `resCodigoIbama`, `origem_codigo`, `uniCodigo`, `traCodigo`, `tieCodigo`, `tiaCodigo`, `claCodigo`, descricoes, fonte e hash da evidencia de classificacao.
- Nao copia participantes, unidades SIGOR, quantidade, comprovante dos participantes, responsavel, revisao ou consentimento de envio.

Em **Dados ambientais**, escolher **Tipo de residuo > ficha da empresa** preenche os codigos. Havendo residuo previamente selecionado, a substituicao pede confirmacao. A quantidade so e preservada se a unidade anterior (ou a unidade negociada do pedido) coincidir com a descricao da ficha. Caso contrario fica vazia para conferencia; nao ha conversao silenciosa. Tratamento e acondicionamento devem ser conferidos para cada carga. Se ainda nao ha ficha, preencher manualmente, salvar os dados do MTR e salvar a ficha para reutilizar nas proximas operacoes.

## PDF e impressao

O manifesto de pedido emitido pela interface conectada pode recuperar seu PDF pela mesma conexao SIGOR da geradora, usando o endpoint privado de documento do frete. A recuperacao exige emissao confirmada, numero governamental, snapshot integro, autorizacao e conexao ativa da unidade correta. URL de homologacao fixa, TLS e bloqueio de redirects; limite de 4 MB, assinatura PDF e marcador EOF verificados. Nenhuma emissao e repetida para recuperar o PDF.

Depois de recuperar o documento, **Baixar MTR** salva o arquivo e **Visualizar e imprimir PDF** abre o documento em outra aba para usar a impressao do navegador. A leitura exige participante autorizado; erros HTML/JSON nunca sao armazenados como PDF. A baixa ambiental continua sendo uma etapa distinta da emissao, pagamento e retirada comercial.

## Validacao e publicacao

Testes usam PostgreSQL descartavel e transportes SIGOR falsos. O teste integrado cobre pedido pago, revisao, envio unico confirmado, recuperacao de PDF, rejeicao de resposta textual e acesso por participante. Isso comprova o fluxo do codigo; nao comprova aceite de um manifesto real pelo SIGOR. Nenhuma emissao governamental foi executada para validar esta alteracao.

Aplicar migration antes do frontend novo. Manter backup privado do banco de teste antes da publicacao. O CNPJ da empresa ZenWaste e as unidades/habilitacoes SIGOR precisam corresponder ao empreendimento usado no teste.
