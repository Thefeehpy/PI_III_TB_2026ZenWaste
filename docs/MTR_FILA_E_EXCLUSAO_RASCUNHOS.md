# MTR: fila de cargas e exclusão de rascunhos

Etapa de 29/11/2026. Escopo de backend e uso do Chromium de testes aprovados
pelo usuário. Complementa `MTR_RESPONSAVEL_E_AVANCO_ETAPAS.md`.

## Funcionamento

1. A compradora confirma a proposta da transportadora e o total do pedido.
   A carga aparece no MTR da vendedora como **Aguardando pagamento**, com acesso
   ao acompanhamento do frete. Não é criado um manifesto antes do pagamento.
2. O pagamento confirmado mantém a criação automática e única do rascunho já
   existente no projeto. A carga passa a **Aguardando emissão do MTR**, com
   **Conferir MTR** para abrir os dados ambientais.
3. A geradora confere os dados e registra a revisão pelo responsável declarado
   com nome e RE/matrícula. Os controles de autorização da integração continuam
   valendo para o envio à CETESB e para a recuperação do PDF.
4. A emissão oficial confirmada leva o manifesto para **Histórico**. Uma
   simulação concluída não remove uma carga paga da pendência de emissão oficial.

O painel separa **Cargas pendentes**, **Rascunhos** e **Histórico**. Os rascunhos
de teste iniciais ficam na segunda aba; registros revisados, preparados ou
processados ficam no histórico, preservando a distinção entre simulação e
emissão oficial. Reservas expiradas ou cancelamento solicitado deixam de aparecer
como pagamento pendente. A autorização é sempre limitada à empresa autenticada.

## Exclusão de rascunhos

**Excluir rascunho** exige confirmação e só fica disponível para um rascunho
independente em estado inicial, sem revisão ou intenção/tentativa de emissão.
Pedidos pagos, fretes vinculados e registros revisados ou com envio preparado,
em processamento, rejeitado, confirmado ou indeterminado ficam protegidos.

A exclusão grava `RascunhoMTR.excluido_em`, incrementa a versão e acrescenta um
evento imutável. Não apaga o registro nem o histórico do banco. O rascunho deixa
de aparecer nas listas e não aceita leitura ou edição pelos endpoints normais.

O comando usa autenticação empresarial, versão esperada e chave de idempotência.
Se a resposta se perder, a interface mantém o comando pendente e consulta o
recibo original. Não repete a exclusão nem tenta abrir um rascunho já excluído.

## API e banco

- `GET /api/mtr/painel/`: parâmetros `secao=cargas|rascunhos|historico`,
  `pagina`, `tamanho_pagina` (1–50) e `busca`. A resposta traz contagens por
  etapa, paginação e resumos sem carregar os dados ambientais completos.
- `POST /api/mtr/rascunhos/{id}/excluir/`: corpo `{"versao": 1}` e cabeçalho
  `Idempotency-Key`. Retorna `{"id": "...", "excluido": true}`.
- Migration `mtr.0008_rascunhomtr_excluido_em`, aditiva e sem alteração dos
  registros existentes. Aplicada no banco local depois do backup validado
  `.workspace/backend-local/backups/antes-fila-exclusao-mtr-20261129-161828.dump`.
- Nenhuma regra de negociação, pagamento ou envio governamental foi relaxada.

## Organização da interface

A tela principal prioriza as cargas e o estado atual. Os cartões mostram
referência, material, quantidade, empresas envolvidas e uma ação. As orientações
ficam recolhidas em **Como funciona** e as ferramentas de teste continuam
recolhidas, ambas abaixo da lista. A navegação das quatro etapas aparece apenas
ao abrir um manifesto. O estado não é repetido em outro cartão durante a edição.
Descrição de procedência, revisão, documentos e rastreabilidade permanecem no
fluxo do documento.

A captura inicial desta rodada, `test-results/mtr-fila-antes.png`, foi feita
depois do primeiro enxugamento textual; ela não representa integralmente a
versão anterior. Nela, os rascunhos ainda dividiam uma única lista. As principais
melhorias são separar os tipos de registro, identificar a próxima etapa pelo
estado real e oferecer descarte apenas onde é permitido.

Os controles usam rótulos acessíveis, confirmação de exclusão e navegação por
abas. Os testes verificam foco e avanço da jornada, erros e respostas atrasadas.
Essas verificações não equivalem a uma certificação completa de acessibilidade.

## Validação

- 12 testes novos de API aprovados: transição com pagamento, fila sem proposta,
  expiração, cancelamento, isolamento, mais de cinquenta registros, exclusão,
  idempotência, versão, revisão, resultados indeterminados e emissão simulada
  versus oficial. Uma preparação de teste foi corrigida para criar os candidatos
  antes de introduzir resultado indeterminado; a proteção existente bloqueou
  corretamente a tentativa inicial de criar outra referência depois disso.
- Os outros 53 testes executados de regressão de MTR operacional, responsável
  declarado e pedidos/fretes passaram. Os 12 casos novos passaram no reteste.
- 47 testes de frontend aprovados no conjunto de MTR, considerando o reteste
  dos 8 casos da fila após o último ajuste. Incluem recuperação de exclusão
  incerta sem repetir comando, paginação, separação de abas, confirmação de
  exclusão e a distinção de simulação e emissão.
- Logs locais: `test-results/mtr-fila-*`.
- TypeScript e ESLint aprovados sem erros ou avisos. Os 32 testes de interface
  operacional, fila e preparação foram repetidos e passaram após o ajuste final
  da posição das orientações.
- O cenário completo de compra no Chromium passou e confirmou a fila antes e
  depois do pagamento, com acesso ao rascunho correto. Capturas em
  `test-results/test_zenwaste_fretes_e2e_68bb6924725f/`.
  Na mesma rodada, o teste de revisão identificou uma apresentação duplicada do
  estado da simulação; a repetição foi removida na interface.
- A conferência de leitura do sistema local retornou HTTP 200 nas três seções
  autenticadas e no frontend, sem modificar manifestos existentes.
- Os dois testes de MTR no Chromium passaram após a remoção do estado repetido:
  revisão por nome/RE com avanço automático e simulação, e criação/exclusão de
  rascunho de teste com confirmação, tema escuro e viewport de 390 px sem
  rolagem horizontal. A rodada utilizou frontend compilado, preservou o estado
  comercial e registrou zero baixas de estoque. Banco descartável removido.
  Evidências em `test-results/test_zenwaste_fretes_e2e_e3f4eb778ccd/`.
- Após a inspeção das capturas, os cartões receberam disposição vertical no
  celular para manter texto e ações legíveis. O campo de busca também recebeu
  uma indicação mais curta.
- Compilação de produção final aprovada após esse ajuste visual
  (`test-results/mtr-fila-build-final.log`). Capturas finais da instalação local
  em `test-results/mtr-fila-depois-cargas.png`,
  `test-results/mtr-fila-depois-rascunhos.png` e
  `test-results/mtr-fila-depois-escuro.png`, verificadas visualmente. Os dois
  rascunhos locais existentes foram preservados.

Não foi realizado push. `.workspace` continua ignorada pelo Git e contém apenas
materiais locais, incluindo backups e configurações que não devem ser publicados.
