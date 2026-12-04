# Evidências INT-05 — 02/12/2026

## Ambiente e verificações

Windows, Node 26.13.1, Vite 5.4.21, Vitest 3.2.4, Playwright 1.59.1 e Chrome
local headless. Rota real do Vite: `http://localhost:8080/market-intelligence`.
Dependências existentes reaproveitadas localmente; nenhum lockfile alterado.
Sem backend ou conexão a banco. As requisições de API do navegador foram
interceptadas por fixtures sintéticas, incluindo sessão/empresa.

| Verificação final | Resultado |
| --- | --- |
| Vitest completo na base atual, 57 arquivos | 705 passaram; 2 TODOs preexistentes |
| Novos testes unitários INT-05 | 32 passaram, incluídos no total acima |
| Chrome/Playwright, INT-05 + integrações existentes | 13 passaram |
| TypeScript, projetos app e node | Passou, sem emissão |
| ESLint, arquivos alterados | Passou |
| Build de produção | Passou |
| Preview de produção no Chrome, porta temporária 8082 | Demonstração ausente, inclusive com `?modo=demonstracao` |
| Inspeção dos assets de produção | Sem IDs `DEMO-ZW-` ou gerador `ERRO_SINTETICO` |
| Super Brain: preflight, validador e testes | Uma claim própria, zero conflitos; validador OK; 9 testes passaram |

Comandos, executados na worktree da entrega:

```powershell
# Node 26: desativa WebStorage experimental somente neste processo de teste.
$env:NODE_OPTIONS='--no-experimental-webstorage'
npm test -- --maxWorkers=2
node node_modules/typescript/bin/tsc --noEmit -p tsconfig.app.json
node node_modules/typescript/bin/tsc --noEmit -p tsconfig.node.json
node node_modules/eslint/bin/eslint.js src/pages/MarketIntelligence.tsx src/features/inteligencia-mercado tests/mercado tests/frontend/integracoes.spec.ts
node node_modules/@playwright/test/cli.js test --config tests/mercado/playwright.config.ts
npm run build
```

O primeiro Vitest detectou incompatibilidade entre WebStorage experimental do
Node 26 e JSDOM; a opção por processo resolveu sem alterar configuração do
projeto. A execução inicial restrita do esbuild precisou ser repetida com
permissão de execução local. Um seletor Playwright foi refinado para distinguir
o cartão de média dos valores iguais na tabela. Os resultados da tabela acima
são das execuções finais. Após a atualização da base para `cc201ce`, a regressão
completa passou (705 testes, 186,66 s). A inspeção visual detectou pontos brancos
encobrindo a curva em telas estreitas: os pontos agora usam a mesma cor da
linha. Depois desse ajuste, passaram novamente os 32 testes focados, os 13
testes Chrome com novas verificações de cor, TypeScript, lint e build.

O build mantém avisos de tamanho do bundle principal (>500 kB, cerca de 1,35 MB /
382 kB gzip) e base Browserslist antiga. A suíte existente emite avisos de
`act`/React Router; não foram modificados testes alheios ou TODOs para ocultá-los.

## Cobertura

- Cliente: filtros contratados, autenticação pelo cliente existente, encoding
  de cursor/ID assinado, rejeição de resposta incompatível e números inválidos,
  lacunas, bloqueios financeiros e consistência entre páginas/histórico.
- Hooks: resposta atrasada entre empresas/perspectivas, troca de token,
  cancelamento, paginação, divergência de digest e ausência de fallback.
- UI: demonstração opt-in, cenários, filtros e seções bloqueadas; fixtures de
  histórico conciliadas com a contagem e média das janelas apresentadas.
- Chrome: desktop 1440×1000, celular 390×844 sem overflow horizontal, abas por
  teclado, tabela com rolagem por teclado, filtros, compras/vendas, 30/90 dias,
  comparação, cotação isolada visível, cursores e troca de empresa.
- Regressões: toda a suíte Vitest, inclusive serviços/sugestões de mercado; cinco
  integrações de navegador de marketplace, reservas, inteligência, publicação e
  auditoria de fretes. Testes de backend não se aplicam ao diff desta entrega.

## Capturas reproduzíveis

Geradas pelo Playwright acima. **Todas contêm fixtures sintéticas**. Capturas
com o modo “Conectado” validam apresentação do contrato interceptado, não uma
API real nem negociações produtivas.

| Captura | Cenário |
| --- | --- |
| [Desktop](evidencias/desktop-demonstracao.png) | Demonstração explícita, filtros, comparação e histórico |
| [Celular](evidencias/celular-demonstracao.png) | Demonstração 390×844, aba de compras |
| [Referências](evidencias/referencias-bloqueadas.png) | Bloqueios de licença e conversão cambial |
| [Espera financeira](evidencias/conectado-evidencia-pendente.png) | Resposta com limitação MOCK; resultados indevidos descartados |
| [Indisponibilidade](evidencias/conectado-indisponivel.png) | HTTP 503, sem ativação automática da demonstração |

Para repetir sem Chrome instalado, instale/configure previamente um navegador
compatível com o `channel: chrome` deste perfil de teste. Não é necessário
iniciar backend, importar dados externos ou configurar credenciais.
