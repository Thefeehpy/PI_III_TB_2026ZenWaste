# Piloto Pix com Asaas Checkout em sandbox

O piloto usa as tentativas, reservas, inbox de webhooks, conciliação FIN-02 e baixa de estoque FIN-03 já existentes. Ele envia ao Asaas somente o valor do material; o frete continua separado. Cartão, produção e divisão automática entre vendedoras não fazem parte deste piloto.

## Configuração de servidor

Configure no ambiente do backend, sem usar variáveis `VITE_` para segredos:

- `ASAAS_CHECKOUT_SANDBOX_ENABLED=true`
- `ASAAS_SANDBOX_API_KEY`: chave criada na conta Asaas Sandbox
- `ASAAS_SANDBOX_WEBHOOK_TOKEN`: token aleatório exclusivo do webhook, com 32 a 255 caracteres sem espaços; não reutilize a chave de API
- `ASAAS_SANDBOX_WALLET_ID`: `data[0].id` em `GET https://api-sandbox.asaas.com/v3/wallets/` feito com essa mesma chave. A resposta precisa identificar uma única carteira.
- `ASAAS_SANDBOX_SELLER_COMPANY_ID`: PK da única empresa vendedora de teste vinculada à conta acima
- `ASAAS_SANDBOX_CALLBACK_BASE_URL`: origem HTTPS pública do frontend ZenWaste

O adaptador usa uma URL de API fixa em `api-sandbox.asaas.com`. Ele compara o identificador da carteira devolvido por `/wallets/` com a conta configurada antes de criar sessão ou conciliar pagamento. Uma ordem de outra empresa vendedora é recusada. A URL hospedada do checkout usa `https://sandbox.asaas.com/checkoutSession/show/{id}` e deve corresponder ao identificador persistido da sessão.

Configure no Asaas Sandbox um webhook `POST` para `/api/payments/webhooks/asaas-sandbox/`, com o `authToken` configurado acima e os eventos `CHECKOUT_CREATED`, `CHECKOUT_PAID`, `CHECKOUT_CANCELED` e `CHECKOUT_EXPIRED`. O frontend pode habilitar o fluxo conectado com `VITE_FIN04_CHECKOUT_ASAAS_SANDBOX=true` em modo de desenvolvimento.

## Roteiro de demonstração

1. Aplique as migrações e confirme que a API alcança a conta sandbox autorizada. Confira em **Pix → Minhas chaves** se a conta de teste possui uma chave Pix ativa antes de gerar o Pix.
2. Entre como empresa compradora de teste e abra um pedido elegível da empresa vendedora configurada em **Minhas compras**. Com uma proposta de frete escolhida, use **Pagar material com Pix no Asaas Sandbox**. Para voltar a uma tentativa em andamento ou conferir a confirmação do material enquanto o frete está pendente, use **Acompanhar Pix do material**.
3. Na revisão, mostre o preço do material e o frete em linhas separadas. O Checkout deve apresentar apenas o material e Pix.
4. Inicie o pagamento e abra a página hospedada Asaas. Atualizar o ZenWaste ou voltar pela URL de sucesso deve recuperar a mesma tentativa; a URL de retorno não confirma pagamento.
5. Pague com o fluxo Pix de teste da conta Asaas Sandbox e aguarde `CHECKOUT_PAID`.
6. Confirme no status da API o recibo reconciliado, o valor do material e o cumprimento do pedido. Reenvie o mesmo evento de webhook: ele deve permanecer idempotente e não gerar nova movimentação de estoque.
7. Repita com um pedido de outra empresa vendedora e confirme que o ZenWaste o recusa antes de criar uma sessão Asaas.

Para aceitar uma confirmação, o backend consulta a conta autenticada e as cobranças filtradas pelo ID do Checkout. Exige exatamente uma cobrança com ID recuperável, `billingType=PIX`, status `CONFIRMED` ou `RECEIVED` e valor exato. A referência externa precisa corresponder à tentativa quando o Asaas a retorna. Se ela estiver ausente, a consulta da própria cobrança precisa devolver o ID exato da sessão já persistida. A baixa de estoque continua protegida pela restrição única da obrigação comercial e pelo registro de efeito FIN-03.

Se o Asaas devolver HTTP 400 com `invalid_object` na criação, corrija o campo rejeitado e reaproveite a mesma tentativa e referência. O despacho distingue essa recusa explícita de um timeout. Após um resultado incerto, consulte a sessão original e mantenha a tentativa pendente quando não for possível identificá-la.
