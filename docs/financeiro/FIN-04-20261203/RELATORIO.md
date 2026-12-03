# FIN-04 — Checkout hospedado navegável

Entrega de frontend em 03/12/2026 por `codex-greis-win01`. Branch `feature/fin-04-checkout-greis-20261203`, criada diretamente de `backend-pg` em `cc201cefe28404e5ff2be86dc70ce175a3df0a62`. Claim oficial `FIN-04-20261203`, publicada antes das edições, com os escopos `frontend/pagamentos`, `frontend/routes`, `tests/pagamentos`, `api/contracts/pagamentos` e `docs/financeiro`.

## Abrir e testar

Endereço local: **http://localhost:8081/checkout/hospedado**. A porta 8080 já estava ocupada por outros frontends, que foram preservados. O servidor desta entrega usa exclusivamente a worktree da FIN-04.

```powershell
cd C:\Users\greis\Documents\gustavo\PI\zenwaste-fin04-greis-20261203
npm run dev -- --host localhost --port 8081 --strictPort
```

1. Na entrada, escolha a empresa fictícia e o cenário. Clique em **Abrir pedido de demonstração**.
2. Revise item, quantidade, recebedora e material. Na empresa A, o material é R$ 20,00 e o frete separado é R$ 125,50; o checkout inclui apenas R$ 20,00.
3. Clique em **Preparar checkout simulado** e em **Ir ao checkout local simulado**. Nenhum dado de cartão é solicitado.
4. Escolha o resultado e clique em **Simular retorno à aplicação**. A opção inicial retorna com `approved=true`, mas mantém o pagamento aguardando: somente a consulta ao serviço fictício define o estado exibido.
5. Recarregue a página ou abra o acompanhamento. A mesma intenção e tentativa continuam disponíveis. Para reiniciar um cenário, volte à entrada e abra novamente o pedido fictício: essa ação explícita limpa somente os dados sintéticos da empresa selecionada.

Rotas da demonstração:

- Revisão: `/checkout/hospedado/pedido/pedido-demo-fin04?demo=A`.
- Checkout local: `/checkout/hospedado/simulador/tentativa-demo-A?demo=A`.
- Retorno/acompanhamento: `/checkout/hospedado/pedido/pedido-demo-fin04/status?demo=A&approved=true`.

O aviso **Demonstração · dados fictícios** acompanha todas as etapas. A demonstração exige desenvolvimento/testes e escolha explícita; erro do serviço não a habilita. No build de produção, as fixtures não são incluídas e parâmetros `demo`/`approved` não liberam o fluxo.

## Implementação e recuperação

`src/features/checkout-hospedado` contém DTOs, validação das respostas, cliente com transporte injetável, persistência mínima da intenção, hook de recuperação, serviço fictício e páginas. Reutiliza `CheckoutShell`, `PaymentPanel`, tema e componentes existentes. O shell ganhou apenas rótulos opcionais das etapas, preservando os valores padrão do checkout atual.

O corpo de criação contém exclusivamente `finalidade: "material"` e `snapshot_digest`, acompanhado de `Idempotency-Key`. Total e recebedora não são enviados pelo navegador. A resposta é validada contra empresa, pedido, digest, moeda e valor do material recebido na revisão. O transporte é simulado; não existe conexão HTTP nova com backend nesta etapa.

A intenção é gravada antes do POST. O cache guarda chave, finalidade/digest e ID da tentativa quando conhecido; não guarda URL, valor, recebedora ou confirmação. Um lock síncrono bloqueia cliques repetidos. Em resposta perdida, consulta-se o status e recupera-se a tentativa conhecida. Sem ID, o replay explícito exige `replay_permitido` e preserva exatamente chave e conteúdo, inclusive após recarga. Conflito de revisão não substitui a intenção; expiração não cria automaticamente outra tentativa. Não há repetição ilimitada em segundo plano.

O cache garante continuidade local, não unicidade financeira entre abas/dispositivos. Essa garantia continua pertencendo às constraints e à autorização do backend. Trocas de empresa, conta/sessão ou rota invalidam a visualização anterior e abortam ou descartam respostas atrasadas. Os testes verificam também mudança do token durante uma requisição.

Redirecionamento exige sessão recém-consultada, compatível com a revisão, ativa, não vencida e com `redirect_confirmado`. MOCK só permite a rota local exata da tentativa e empresa, em desenvolvimento/testes. A preparação para homologação aceita apenas HTTPS na origem exata `https://www.mercadopago.com.br`, caminho `/checkout/`, sem usuário/senha, fragmento ou porta alternativa. Essa política foi testada com strings sintéticas; não houve navegação ao provedor. A interface atual navega somente ao simulador local.

O retorno sempre monta a tela de status e consulta o serviço. Query strings não comprovam pagamento. A confirmação exige estado confirmado, recibo, valor confirmado igual ao material e ausência de pendências. Mesmo a confirmação da demonstração é apenas uma fixture: não libera estoque, frete, MTR ou indicadores e não contorna a conciliação da FIN-03.

A rota nova monta fora dos providers de estoque/marketplace para evitar consultas automáticas comerciais durante a demonstração. O contexto de autenticação existente permanece na raiz; seus contratos não mudaram. As rotas originais continuam com seus providers e checkout cartão/Pix existentes.

## Contrato proposto e dependências

Na inspeção inicial, os PRs [#40 — FIN-02](https://github.com/Thefeehpy/PI_III_TB_2026ZenWaste/pull/40) (`7d346e93b21a9fc4003b89dfb7daf668c67e9788`) e [#43 — FIN-03](https://github.com/Thefeehpy/PI_III_TB_2026ZenWaste/pull/43) (`b9da41766cdecace11cb0b949137c59b1d335910`) estavam abertos em rascunho. #43 está empilhado na branch da FIN-02. Nenhuma dessas branches foi modificada ou incorporada. A FIN-04 apresenta diff próprio de frontend, testes e documentação sobre `backend-pg`.

O cliente usa o contrato proposto FIN-00, refinado por fixtures tipadas. **Os endpoints abaixo ainda precisam ser implementados e revisados no backend**; a FIN-03 não os publica. Os caminhos internos do cliente omitem o prefixo HTTP `/api`, que caberá ao transporte futuro.

| Método e caminho proposto | Finalidade / requisito |
| --- | --- |
| `GET /api/orders/{id}/checkout-review/` | Extensão proposta: revisão congelada com empresa, item/quantidade, material em centavos BRL, recebedora opcional, frete separado, digest e permissão explícita de replay. |
| `POST /api/orders/{id}/checkout/` | Contrato FIN-00: finalidade material, digest e chave idempotente; retornar sessão ou resultado indeterminado, sem aceitar total/recebedora do navegador. |
| `GET /api/orders/{id}/payment-status/` | Estado autoritativo, tentativa atual, valor confirmado, última conferência e pendências. |
| `GET /api/orders/{id}/checkout/{tentativa_id}/` | Recuperar a mesma tentativa e obter URL de checkout autorizada pelo servidor, quando ainda utilizável. |

`contrato.ts` explicita os DTOs. Além dos campos propostos na FIN-00, as fixtures exercitam `snapshot_digest`, `redirect_confirmado`, `replay_permitido` e o envelope de revisão/status; esses detalhes exigem acordo na integração. Não se presume que o total legado do pedido represente material: ele pode incluir frete.

Antes de conectar o cliente, o backend deverá:

- Autorizar a compradora e empresa ativa em todas as consultas; congelar material/recebedora/digest no servidor e validar revisão/idempotência sob concorrência.
- Definir política de nova tentativa, reserva, expiração e conflito; preservar referência/chave em envio indeterminado e retornar permissão de replay somente quando segura.
- Mapear despacho, inbox, conciliação e fatos posteriores da FIN-02/FIN-03 para o status público; confirmação depende da observação server-side e da evidência exigida, sem confiar no retorno do navegador.
- Revisar a allowlist HTTPS com os contratos efetivamente homologados. Confirmar na FIN-05 os campos ainda não comprovados pelo provedor.
- Implementar o transporte autenticado pelo cliente HTTP existente, com isolamento da empresa/sessão. Nesta entrega o modo conectado permanece indisponível, sem fallback automático.

Não houve alteração de backend, migration, configuração versionada, dependências, credenciais, banco, indicadores ou serviços de pagamento existentes. Não houve chamada ao Mercado Pago, cobrança, webhook exposto, merge ou deploy. O ensaio com contas de teste pertence à FIN-05.

## Validação

As [evidências](EVIDENCIAS.md) registram os comandos, resultados, capturas e limites. A implementação atende à navegação e recuperação com fixtures locais. A conexão com APIs novas depende da entrega de endpoints e da revisão contratual descrita acima.
