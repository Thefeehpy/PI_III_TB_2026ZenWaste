> Documentação central: [índice e continuidade](../../../../documentacao_zenwaste/00_INDICE.md).
> Configuração vigente: PostgreSQL exclusivo. Exemplos abaixo são históricos; não aplicar migrations no banco atual sem autorização. Fretes permanece adiado.

# Pedidos e pagamentos

O app `pedidos` e dono do ciclo de compra. Cada novo checkout cria e sincroniza uma `anuncios.Reserva` vinculada ao pedido e a empresa compradora. A disponibilidade soma pedidos vigentes e compromissos manuais sem pedido, sem somar novamente a reserva vinculada. Metas de captacao legadas continuam distintas de compromissos de estoque.

A modelagem, os relacionamentos, a arquitetura SOLID/patterns e a transicao futura estao consolidados em [modelagem e continuidade](../../../../documentacao_zenwaste/00_INDICE.md). As migrations desta reestruturacao precisam de revisao e homologacao antes de serem aplicadas no banco compartilhado.

## Banco

PostgreSQL e obrigatorio nesta configuracao do Django. Para desenvolvimento, use um banco PostgreSQL local isolado e preencha `BackEnd/.env` a partir de [`BackEnd/.env.example`](../.env.example). Nao use o banco compartilhado para aplicar migrations locais.

```powershell
$env:ZENWASTE_DB_ENGINE = "postgresql"
$env:ZENWASTE_DB_NAME = "zenwaste"
$env:ZENWASTE_DB_USER = "postgres"
$env:ZENWASTE_DB_PASSWORD = "<senha local>"
$env:ZENWASTE_DB_HOST = "localhost"
$env:ZENWASTE_DB_PORT = "5432"
$env:ZENWASTE_SECRET_KEY = "<chave forte gerada fora do repositorio>"
$env:ZENWASTE_DEBUG = "False"
python manage.py migrate
```

O backend carrega `BackEnd/.env` sem sobrescrever variaveis ja definidas no processo. O engine e todas as credenciais PostgreSQL sao obrigatorios; nao ha fallback para SQLite. Credenciais nao devem ser adicionadas ao repositorio. Com `ZENWASTE_DEBUG=False`, uma `ZENWASTE_SECRET_KEY` explicita e obrigatoria.

## Gateway

`ZENWASTE_PAYMENT_GATEWAY=sandbox` ativa o gateway simulado no desenvolvimento local com `DEBUG=True`. Em um ambiente hospedado de homologação com `ZENWASTE_DEBUG=False`, configure `ZENWASTE_PAYMENT_GATEWAY=sandbox` e `ZENWASTE_PAYMENT_SANDBOX_HOMOLOGACAO=true` no backend. O Pix sandbox é fictício e nunca movimenta dinheiro. Fora de DEBUG, o gateway padrão é `disabled`.

Um gateway real deve implementar `pedidos.integracoes.IntegracaoPagamento` e ser apontado por `ZENWASTE_PAYMENT_GATEWAY_CLASS` com o caminho Python da classe. O adaptador concreto e responsavel por tokenizar/processar no PSP, idempotencia no provedor, cancelamento, verificacao da assinatura nativa do webhook (sobrescrevendo `validar_notificacao`) e normalizacao dos estados para `ResultadoPagamento`. O token recebido da aplicacao nunca deve conter PAN/CVV; esses dados ficam nos campos hospedados/SDK do PSP.

O piloto Pix Asaas em sandbox e configurado pelas variaveis `ASAAS_*` do arquivo de exemplo do backend. A chave API, o token exclusivo de webhook, o `walletId`, o ID da unica vendedora autorizada e uma origem HTTPS de callback precisam vir da conta/ambiente local; o ZenWaste nao inventa esses identificadores. Veja [ASAAS_PIX_SANDBOX.md](ASAAS_PIX_SANDBOX.md) antes de habilitar `ASAAS_CHECKOUT_SANDBOX_ENABLED`.

Para habilitar o endpoint de webhook e necessario definir `ZENWASTE_PAYMENT_WEBHOOK_SECRET`. O contrato interno atual assina o corpo bruto com HMAC-SHA256 no header `X-Payment-Signature`; provedores que tenham outro protocolo devem verificar sua assinatura dentro do adaptador, antes de normalizar o evento.

## API

Todas as rotas de pedido exigem `Authorization: Bearer <token da empresa>` e pedidos ficam visiveis apenas para a empresa compradora.

| Metodo | Rota | Uso |
| --- | --- | --- |
| POST | `/api/orders/` | Criar pedido; recebe `listingId`, `quantity` e `buyer`; requer `Idempotency-Key` |
| GET | `/api/orders/` | Historico da empresa autenticada |
| GET | `/api/orders/<uuid>/` | Detalhes e status |
| POST | `/api/orders/<uuid>/payments/` | Iniciar cartao com token do provedor; requer `Idempotency-Key` |
| POST | `/api/orders/<uuid>/pix/` | Criar ou recuperar Pix; requer `Idempotency-Key` |
| POST | `/api/orders/<uuid>/cancel/` | Cancelar pedido ainda nao pago |
| POST | `/api/orders/<uuid>/sandbox-result/` | Simular resultado Pix apenas em sandbox local |
| POST | `/api/payments/webhooks/<provider>/` | Receber evento final assinado pelo provedor |

O backend recalcula preco e total a partir do anuncio. Pedidos ativos reservam quantidade sem baixar estoque; cancelamento ou expiracao libera a reserva. Nesta etapa, a confirmacao de pagamento ainda baixa o saldo, registra uma movimentacao e encerra a reserva vinculada em uma transacao. No fluxo futuro acordado, a baixa sera transferida para a expedicao; transporte/MTR ainda nao foram implementados. Baixas manuais e alteracoes/finalizacoes de anuncio nao podem consumir saldo reservado.

Valores monetarios sao armazenados em `Decimal` de duas casas e expostos como centavos inteiros. PAN e CVV nao sao aceitos nem persistidos. `Pedido`, `TentativaPagamento` e `EventoWebhook` mantem snapshots, tentativas idempotentes e deduplicacao de eventos.

## Limites conhecidos

O app fornece a fronteira e o fluxo sandbox, nao uma integracao comercial com PSP. Antes de cobrar em producao, escolha o provedor, implemente seu adaptador concreto e teste os webhooks e cancelamentos no ambiente de homologacao. Tambem e necessario executar um worker agendado para expirar reservas e reconciliar pagamentos pendentes; no momento a expiracao e aplicada quando pedidos sao consultados ou pagos.
