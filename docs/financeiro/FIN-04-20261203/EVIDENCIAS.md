# FIN-04 — Evidências locais, 03/12/2026

Ambiente: Windows, Node 26.13.1, Vite 5.4.21, Chrome headless via Playwright. Branch `feature/fin-04-checkout-greis-20261203`, base `cc201cefe28404e5ff2be86dc70ce175a3df0a62`. Somente frontend e fixtures sintéticas; nenhum backend ou banco foi iniciado. O preflight, a claim e o encerramento usam exclusivamente os scripts oficiais do Super Brain.

## Resultados

| Verificação | Resultado observado |
| --- | --- |
| Vitest completo | **703 passaram, 2 TODO preexistentes**, 57 arquivos, 133,79 s. |
| Vitest focado final | **59 passaram**, 7 arquivos, 12,12 s; inclui os 30 testes novos e regressões de checkout/serviços legados. Não é uma contagem adicional à suíte completa. |
| Playwright final | **13 passaram**, 1,5 min: 8 cenários FIN-04 e 5 regressões existentes de integrações frontend. |
| TypeScript | `tsc --noEmit` para app e configuração Node, sem erros. |
| ESLint | Arquivos alterados de frontend e testes, sem erros. |
| Build de produção | Passou, 14,02 s; avisos de Browserslist antigo e chunk principal acima de 500 kB permanecem. |
| Preview do build de produção no Chrome | Sem gerador de fixtures no bundle, sem opção de demonstração, query `demo=A&approved=true` sem habilitar demonstração ou confirmação; zero chamadas de API na rota anônima verificada. |
| Super Brain | Validador de contexto passou; **9 testes passaram**. |

Comandos reproduzíveis na worktree:

```powershell
# Compatibilidade local do Node 26: variável apenas deste processo.
$env:NODE_OPTIONS = '--no-experimental-webstorage'
npx vitest run
npx vitest run src/features/checkout-hospedado src/pages/Checkout.test.tsx src/pages/CheckoutPayment.test.tsx src/services/demo-payment-service.test.ts src/services/api-payment-service.test.ts
npx tsc --noEmit -p tsconfig.app.json
npx tsc --noEmit -p tsconfig.node.json
npx eslint src/App.tsx src/components/payment/CheckoutUI.tsx src/features/checkout-hospedado tests/pagamentos
npm run build
npx playwright test --config tests/pagamentos/playwright.config.ts
```

O servidor de desenvolvimento desta tarefa usa a porta 8081, preservando os processos existentes na 8080. Como descrito no [relatório](RELATORIO.md), a demonstração é aberta explicitamente em http://localhost:8081/checkout/hospedado.

## Cobertura dos testes

- Duplo clique: um POST e uma tentativa. Corpo contém só finalidade/digest e não aceita campos extras de preço ou recebedora.
- Resposta perdida após gravação: recuperação por consulta, mesma tentativa/chave, um POST, inclusive após recarga.
- Resposta perdida ainda sem ID visível: reload seguido de recuperação repete a mesma chave e corpo; dois POSTs, uma tentativa. Sem permissão de replay, nenhum novo POST.
- Intenção gravada antes do envio; falha de persistência impede criação. Cache alterado/divergente não autoriza substituição de digest ou URL.
- Conflito de revisão mantém chave original e exige atualização; sessão expirada não abre checkout nem cria nova tentativa automaticamente.
- Retorno com `approved=true` mantém aguardando sem confirmação do serviço. Estados em conciliação, confirmado pela fixture e expirado vêm da consulta local, não da query string.
- URL inválida, protocolo/origem divergente, sessão vencida e redirecionamento não confirmado não geram ação navegável.
- Troca de empresa descarta item/tentativa anterior; resposta atrasada da empresa A não substitui B. Mudança de token durante consulta também invalida a resposta.
- Indisponibilidade mantém a tela fechada e oferece consulta explícita; nunca ativa demonstração automaticamente. Produção não oferece demonstração, inclusive com parâmetros manipulados.
- Desktop 1440 px e celular 390 px: revisão, retorno, sem transbordamento horizontal; controles nativos e navegação por teclado verificados. Etapas usam rótulos curtos legíveis no celular.
- Checkout legado: escolha de cartão e seus campos continuam disponíveis; Pix gera a rota existente com ação de copiar código. Os cinco testes de integrações existentes também passaram.

Os testes hospedados verificam ausência de chamadas às APIs comerciais quando abertos anonimamente. Os testes legados interceptam as chamadas de autenticação/pedidos/estoque/marketplace/notificações com fixtures; não validam um servidor real. Recursos HTTPS de terceiros foram bloqueados nas verificações de navegador.

As primeiras execuções de navegador identificaram rótulos de seleção pouco precisos para automação e uma fixture incompleta de estoque no cenário legado. Foram acrescentados nomes acessíveis aos selects e corrigida a fixture para incluir `movements`; o teste legado seleciona explicitamente Crédito, pois o checkout existente inicia em Pix. A execução final dos 13 cenários passou sem alterar a implementação de cartão/Pix.

## Capturas

Todas as imagens contêm apenas dados fictícios locais.

- [Revisão desktop — material e frete separados](evidencias/revisao-desktop.png).
- [Checkout local simulado — sem coleta de cartão](evidencias/checkout-local.png).
- [Retorno em conciliação](evidencias/retorno-conciliacao.png).
- [Retorno confirmado exclusivamente pela fixture](evidencias/retorno-confirmado.png).
- [Serviço indisponível](evidencias/indisponivel.png).
- [Revisão no celular, sem transbordamento](evidencias/celular-revisao.png).

## Limites da comprovação

As fixtures validam comportamento e contrato proposto do frontend. Não provam disponibilidade de novos endpoints, aceitação dos DTOs pela FIN-02/FIN-03, evidência financeira produtiva ou contrato efetivo do Mercado Pago. A confirmação fictícia não executa baixa comercial nem libera indicadores.

O transporte conectado ainda precisa ser implementado após revisão dos endpoints e autorização server-side. Replays entre abas/dispositivos dependem das garantias do backend, não do cache local. Não foram feitos testes de banco, chamadas externas de pagamento, ensaio FIN-05, cobrança, migrações, merge ou deploy.

Logs completos permanecem locais em `.zenwaste-agent/fin04` fora do repositório; a entrega versiona os testes reproduzíveis e as capturas acima. Publicação, commit e PR são registrados no handoff oficial pelo `brain.py finish`.
