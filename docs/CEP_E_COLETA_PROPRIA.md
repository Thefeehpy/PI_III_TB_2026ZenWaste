# Endereço por CEP e retirada própria

Na compra do marketplace, a empresa escolhe a modalidade antes de criar o pedido.

## Cotação de frete

O CEP consulta o serviço ViaCEP já usado no cadastro de anúncios. Rua, bairro,
cidade e UF são preenchidos; a compradora informa número e complemento opcional.
Existe opção de endereço sem número. A empresa pode corrigir os dados e preencher
rua/cidade manualmente quando a consulta falhar ou o CEP for genérico.

Uma troca de CEP limpa o endereço anterior e cancela a consulta anterior.
O token da sessão nunca é enviado ao serviço de CEP. O endereço completo segue
no campo `destination` da API existente, com limite de 255 caracteres.

## Retirada por conta da compradora

1. A compradora escolhe o dia e envia a proposta, sem contratar frete.
2. A vendedora encontra a solicitação em **Reservas**, na seção de datas de coleta.
3. A vendedora aprova ou recusa com motivo. A recusa permite propor outro dia.
4. A nova proposta precisa de nova aprovação, inclusive se a anterior já estava aprovada.
5. A aprovação libera o pagamento do material. O horário continua sendo combinado
   diretamente entre as empresas. Aprovar a data não confirma pagamento nem coleta.

A reserva para negociar dura até 24 horas desde a criação do pedido, limitada ao
fim do dia proposto no fuso `America/Sao_Paulo` (Brasília), independentemente do
fuso UTC do servidor. Alterações sucessivas não renovam indefinidamente esse prazo.
Após a aprovação, aplica-se `ZENWASTE_ORDER_RESERVATION_MINUTES` (30 minutos por
padrão), também limitado ao fim do dia. Cancelamento e expiração liberam o saldo;
a aprovação não baixa estoque. A baixa acontece uma única vez no pagamento.

Pedidos anteriores à migration não recebem uma data fictícia e mantêm o fluxo
anterior. Novos pedidos de retirada exigem `pickupDate` na criação, inclusive se
`fulfillment` for omitido. Pedidos com cotação continuam usando `destination`.

## Backend e implantação

Migration: `pedidos/0010_agendamento_coleta_propria.py`. Acrescenta data, situação,
versão, motivo e resposta ao pedido; cria o histórico de comandos do agendamento.
Não contém atualização de dados históricos. Aplicar antes de iniciar a nova API.

Contratos:

- `POST /api/orders/`: `fulfillment: "pickup"` e `pickupDate: "AAAA-MM-DD"`.
- `GET /api/orders/pickup-requests/`: solicitações dos anúncios da vendedora autenticada.
- `POST /api/orders/{id}/pickup/propose/`: `date`, `version` e `Idempotency-Key`.
- `POST /api/orders/{id}/pickup/decision/`: `approve`, `reason` (obrigatório na recusa),
  `version` e `Idempotency-Key`.

O pedido retorna `pickup` com `date`, `status`, `version`, `rejectionReason` e
`respondedAt`. As decisões usam bloqueio de linha, controle de versão e
idempotência por empresa/pedido. A compradora não aprova o próprio agendamento;
transportadoras e outras empresas não consultam nem decidem essa solicitação.
Pix e cartão verificam a aprovação no servidor, independentemente da interface.

## Verificação

- `pedidos/test_coleta.py`: datas, permissões, recusa/nova proposta, aprovação,
  idempotência, versão desatualizada, reserva/expiração, pagamento e legado.
- Frontend: checkout, bloqueio do pagamento, negociação e consulta de CEP,
  incluindo resposta atrasada de outro CEP e preenchimento manual.
- Navegador com API e PostgreSQL descartáveis:
  em `BackEnd`, executar `python -B -m fretes.executar_e2e coleta-propria.spec.ts`.
  Usa dados sintéticos e simula a resposta de CEP; o pagamento é de homologação.
- A prova de cotação existente em `compra-frete.spec.ts` foi adaptada aos campos
  de CEP e número.

Este fluxo não altera a emissão do MTR nem cria frete para retirada própria.
