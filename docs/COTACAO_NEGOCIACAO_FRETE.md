# Cotação e negociação de frete pela compradora

> Atualização de 29/11/2026: a seleção manual foi substituída por cotação aberta
> e a confirmação da carga foi simplificada. O fluxo atual está em
> [Cotação aberta e confirmação simples](COTACAO_ABERTA_CONFIRMACAO_CARGA.md).
> As seções abaixo registram a implementação anterior.

## Problema identificado

O pedido de teste estava em `aguardando_carga`, sem convites. No fluxo anterior,
a vendedora confirmava a carga e a compradora precisava voltar ao pedido para
convidar transportadoras. Criar a compra não enviava uma oportunidade.
Também faltavam a sugestão de preço da compradora e a troca de contrapropostas.

## Fluxo implementado

1. A compradora escolhe cotação, informa o destino por CEP, sugere um valor total
   de frete e seleciona pelo menos uma transportadora no checkout.
2. O pedido e os convites preparados são persistidos, sem iniciar o pagamento.
3. A vendedora acessa **Fretes e auditoria**, abre **Confirmar dados da carga** e
   informa origem, peso, cubagem, volumes e condições de carregamento.
4. Ao confirmar, a carga entra em cotação. As oportunidades passam automaticamente
   a aparecer nos portais das transportadoras previamente selecionadas.
5. A transportadora vê o valor sugerido e envia seu preço, prazo e condições.
6. A compradora pode escolher a oferta ou fazer uma contraproposta individual.
7. A transportadora aceita a contraproposta ou responde com outra oferta.
8. A compradora revisa a proposta vigente e o total de material mais frete.
9. A contratação só acontece após o pagamento de homologação confirmado.

O valor sugerido é uma referência para negociar. Não é cobrado automaticamente,
não substitui o preço ofertado pela transportadora e não limita suas propostas.
A confirmação da carga continua necessária; o sistema não inventa peso, volume
ou condições operacionais.

## Pedidos existentes

Pedidos anteriores não recebem valor ou transportadoras fictícios. A compradora
pode abrir seu acompanhamento, salvar um valor sugerido enquanto não há cotações
e preparar os convites mesmo antes da confirmação da carga. Não é necessário
cancelar o pedido apenas para acrescentar convites.

Os parâmetros novos de criação são opcionais na API por compatibilidade, mas
obrigatórios no novo checkout. A retirada própria não aceita esses parâmetros e
continua com seu fluxo de aprovação da data.

## Persistência e contratos

Migrations aditivas:

- `fretes/0005_negociacao_cotacao_frete.py`: autor e versão da oferta atual,
  mais eventos imutáveis de negociação.
- `pedidos/0011_negociacao_cotacao_frete.py`: valor sugerido no transporte do pedido.

O cadastro da compra aceita `freightBudget` como decimal de reais e `carrierIds`
como lista de identificadores. IDs duplicados, empresas sem papel de
transportadora, empresas inativas e partes comerciais do próprio pedido não
podem receber o convite.

Comandos autenticados do frete, todos com `Idempotency-Key`:

| Endpoint | Corpo |
| --- | --- |
| `POST /api/fretes/{id}/convidar-transportadoras/` | `transportadoras_ids`; prepara convites antes da carga ou libera imediatamente quando já está cotando. |
| `POST /api/fretes/{id}/sugerir-valor/` | `valor`; exclusivo da compradora, antes de receber cotações. |
| `POST /api/fretes/{id}/negociar-cotacao/` | `cotacao_id`, `versao`, `valor`, `prazo_dias`, `observacao`. |
| `POST /api/fretes/{id}/aceitar-contraproposta/` | `cotacao_id`, `versao`; exclusivo da transportadora da proposta. |

`POST /api/orders/{id}/shipping/select/` passa a exigir `versao_cotacao` para
propostas com versão de negociação, além da confirmação e do total em centavos.
Cotações antigas na versão zero mantêm compatibilidade.

O DTO de cotação inclui `versao_negociacao`, `ofertada_por_id` e `negociacao`.
O DTO do pedido inclui `shipping.suggestedFreightCents`; cada proposta informa
`version` e `awaitingCarrier`.

## Regras de integridade

- Só compradora e transportadora daquela cotação podem negociar.
- As ofertas se alternam. Quem acabou de propor aguarda a outra empresa.
- Uma oferta da compradora bloqueia sua seleção até o aceite ou nova oferta da
  transportadora. A compradora não pode aceitar a própria contraproposta.
- A transportadora aceita exatamente a versão e os termos recebidos; o comando
  de aceite não recebe um preço alternativo.
- Versões antigas são rejeitadas. A interface pede nova revisão quando preço,
  prazo, condições ou autor da oferta mudam.
- Depois da seleção para pagamento, negociação e novos convites ficam bloqueados.
- Cancelamento e expiração impedem negociação. Negociar não renova a reserva.
- Repetir um comando confirmado não duplica eventos; reutilizar a chave com
  conteúdo diferente gera conflito.
- A transação segue os locks já usados por fretes: empresa autora, pedido e frete.
- A transportadora consulta apenas suas cotações e seu histórico de negociação;
  não recebe ofertas de concorrentes.
- Sugerir preço, convidar e negociar não baixam estoque nem contratam transporte.

## Verificação

- Frontend: checkout com valor e transportadoras; regressão de convites e portal;
  envio de contraproposta, aceite, espera pela outra empresa, erro preservando
  rascunho e bloqueio após a seleção; adaptador de pagamento.
- Backend: convites preparados e liberação automática após a carga; permissões,
  privacidade, alternância, histórico, versão, repetição idempotente, expiração,
  valor final e pagamento, além da regressão de coleta própria e portal.
- Navegador: `tests/fretes/compra-frete.spec.ts` percorre checkout, carga,
  oportunidade automática, oferta, contraproposta, aceite, revisão e Pix de
  homologação, com três contextos de empresas e verificação no PostgreSQL.

Execução isolada, a partir de `BackEnd`, usando o Python configurado no projeto:

```powershell
python -B -m fretes.executar_testes_postgresql pedidos.test_negociacao.TestesNegociacaoFrete pedidos.test_coleta fretes.test_portal_transportadora
python -B -m fretes.executar_e2e compra-frete.spec.ts
```

O CEP é simulado no teste de navegador; API e banco são reais e descartáveis.
Não há cobrança real nem chamada ao governo nesses testes.

### Resultados locais em 28/11/2026

- 30 testes distintos de frontend aprovados; os 5 do portal também foram
  repetidos após o ajuste de apresentação da contraproposta e passaram.
- Primeira rodada de backend: 57 testes, 56 aprovados e uma falha na expectativa
  do próprio teste sobre a quantidade de pedidos já existente no cenário.
  Corrigida a expectativa para comparar com a quantidade anterior, o caso foi
  repetido e aprovado. Nenhuma regra de negócio foi relaxada para isso.
- TypeScript, ESLint e build de produção aprovados.
- Navegador Chromium: um percurso integrado aprovado em 2,1 minutos. Valor
  sugerido de R$ 100, oferta da transportadora de R$ 125,50, contraproposta de
  R$ 110 aceita pela transportadora e pagamento total de R$ 114, incluindo
  R$ 4 de material. Estoque baixado uma única vez e rascunho de MTR preservado.
- Banco temporário removido após a prova; frontend e backend locais disponíveis.

Neste ambiente o teste de navegador utilizou `$env:PLAYWRIGHT_CHANNEL = 'chromium'`,
pois o canal Edge padrão do executor não está instalado. Evidências em
`test-results/test_zenwaste_fretes_e2e_2589a6bd33c2`.

## Ambiente local

As migrations foram aplicadas após o backup local
`.workspace/backend-local/backups/antes-negociacao-20261128-140945.dump`.
O backend foi reiniciado e o frontend em desenvolvimento recebe as alterações.

Este trabalho mantém pagamento em homologação, repasse em aberto e o fluxo de
MTR existente. Não publica alterações no GitHub. `.workspace`, credenciais,
backups e evidências em `test-results` continuam fora do versionamento.
