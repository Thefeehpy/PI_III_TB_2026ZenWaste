# Cotação aberta e confirmação simples da carga

Etapa de 29/11/2026, sobre a branch `backend-pg` atualizada por fast-forward até
`c588822`. As alterações locais anteriores foram preservadas antes do pull.

## Fluxo

1. A compradora escolhe cotação de transporte, preenche CEP, número e eventual
   complemento, informa o valor sugerido e clica em **Lançar cotação**.
2. A vendedora vê material, quantidade e trajeto na auditoria e pode
   **Confirmar carga** ou **Recusar**. A confirmação usa os dados já cadastrados;
   pede endereço de coleta ou peso somente quando esses dados essenciais faltam.
3. Após a confirmação, todas as transportadoras ativas podem consultar a
   oportunidade e enviar uma proposta. Não há seleção manual nem limite de
   cinquenta destinatárias. Uma transportadora cadastrada depois da publicação
   também pode participar enquanto a cotação estiver válida.
4. Compradora e transportadora negociam com histórico. Cada transportadora
   acessa suas próprias ofertas e mensagens, sem visualizar as da concorrência.
5. A compradora revisa a proposta vigente e o total do pedido antes do pagamento
   em homologação. O valor sugerido não é uma contratação automática.
6. O link **Acompanhar na auditoria de frete** abre diretamente o frete, onde
   estão propostas, negociação e histórico. A revisão final e o pagamento
   continuam vinculados ao pedido.

Recusar exige um motivo curto, cancela o pedido e libera a reserva sem baixar o
estoque. O motivo fica visível para a compradora. A retirada própria e seu
agendamento continuam disponíveis.

## Backend e compatibilidade

- Migration `pedidos/0012_cotacao_aberta_confirmacao_carga`: adiciona
  `cotacao_publica` e `motivo_recusa_carga`. Torna públicas solicitações ainda
  ativas e com reserva válida; pedidos encerrados ou pagos são preservados.
- Comandos autenticados `confirmar-carga` e `recusar-carga`, exclusivos da
  vendedora, com idempotência e validação de estado.
- Consultas e permissões liberam oportunidades públicas apenas para
  transportadoras ativas que não sejam partes comerciais daquele pedido.
- O convite individual é registrado quando uma transportadora participa,
  preservando o histórico sem criar convites em massa.
- O endpoint anterior de preparação e os campos antigos de convite continuam
  compatíveis. Peso em kg/t é aproveitado sem inventar cubagem ou volumes e sem
  arredondar uma massa que não caiba na precisão do cadastro.
- Reservas vencidas, cancelamentos e cotações encerradas impedem novas ofertas.

## Validação

- 70 testes de backend: cotação pública, mais de cinquenta transportadoras,
  privacidade, permissões, idempotência, recusa, reserva e estoque, negociação,
  coleta própria, portal da transportadora e ESG recebido no pull.
- 239 testes de frontend: checkout, pagamento, confirmação/recusa, negociação,
  coleta própria, compatibilidade do marketplace e relatório ESG.
- TypeScript e ESLint dos arquivos alterados aprovados.
- Um teste completo no Chromium aprovado: lançamento, confirmação com um clique,
  oportunidade disponível a outra transportadora sem convite, oferta,
  contraproposta, aceite, revisão do total, pagamento Pix simulado e acesso direto
  à auditoria. A conferência no PostgreSQL constatou uma única baixa de estoque.
- Logs em `test-results/cotacao-aberta-*`; capturas e resultado do navegador em
  `test-results/test_zenwaste_fretes_e2e_abad111d2176/`.
- A migration local foi aplicada depois do backup PostgreSQL
  `.workspace/backend-local/backups/antes-cotacao-aberta-20261129-114908.dump`.

O teste de navegador usa banco descartável e pagamento simulado. O CEP é
interceptado nesse teste; nenhuma emissão oficial de MTR ou movimentação
financeira real é executada. A emissão governamental continua dependendo das
credenciais de homologação.

Nenhum push foi realizado nesta etapa. `.workspace` permanece fora do Git;
backups e credenciais locais não devem ser publicados.

## Auditoria: aprovação e acompanhamento

A auditoria agora separa os processos em duas abas:

- **Aguardando aprovação**: disponível para a vendedora, mostra suas cargas com
  reserva válida que ainda precisam de confirmação. A decisão apresenta pedido,
  compradora, material, quantidade e trajeto, com os botões de confirmar ou
  recusar. Campos mínimos de coleta/peso só aparecem quando faltam dados.
- **Em acompanhamento**: reúne os demais fretes da empresa, incluindo cargas
  confirmadas, recusadas, processos antigos e fretes avulsos. Situação,
  documentos, histórico, negociação, coleta e MTR continuam nos detalhes.
  Filtros adicionais e demandas internas ficam recolhidos.

A confirmação ou recusa move a tela para o acompanhamento. A confirmação
continua liberando a oportunidade a todas as transportadoras ativas; a escolha
da proposta e a revisão do pagamento permanecem com a compradora. A compradora
acompanha também os pedidos que aguardam a confirmação da vendedora.

O ajuste de backend aprovado é somente de leitura: `GET /api/fretes/` aceita
`secao=aguardando_aprovacao` ou `secao=acompanhamento`, aplicando a separação
antes da paginação. Os indicadores consideram a seção. Sem esse parâmetro, a
consulta preserva o comportamento anterior. Não há migration nova nesta etapa.
Reservas vencidas e cancelamentos solicitados não aparecem como aprovação
pendente. A troca de aba limpa a lista anterior enquanto consulta a nova seção,
evitando apresentar registros antigos após falha ou resposta atrasada.

### Verificação da separação em abas — 29/11/2026

- 15 testes de backend aprovados: 7 para as seções da auditoria e 8 de regressão
  da cotação pública. Incluem paginação com várias páginas, isolamento por
  empresa, confirmação, recusa, expiração e compatibilidade da consulta antiga.
- 263 testes de frontend aprovados no conjunto executado, com 2 casos já
  marcados como pendentes. A primeira execução apontou 6 expectativas de
  navegação que precisavam acompanhar os novos rótulos e o modal; após ajustar
  essas expectativas, os 30 testes dos dois arquivos afetados passaram no
  reteste. Também foram verificados falha de consulta e retorno atrasado.
- TypeScript e ESLint dos arquivos alterados aprovados sem erros ou avisos.
- Compilação de produção e teste completo no Chromium aprovados: aba inicial
  de aprovação, decisão compacta sem abas adicionais, passagem para
  acompanhamento, oportunidade pública, contraproposta, aceite, pagamento
  simulado, acesso da compradora ao histórico e portal em viewport móvel.
  O PostgreSQL de teste confirmou uma única baixa de estoque.
- Evidências do navegador e persistência em
  `test-results/test_zenwaste_fretes_e2e_5c9a9beaffcf/`; logs desta rodada em
  `test-results/auditoria-abas-*`. O banco descartável foi removido ao final.
- Backend local reiniciado sem aplicar migrations. Conferência de leitura do
  frontend e das duas seções autenticadas retornou HTTP 200; seção inválida
  retornou HTTP 400. Nenhum pedido local foi alterado nessa conferência.
