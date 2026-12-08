# Evidências — MTR-DESTINADORA-01

Data: 08/12/2026. Base `05f2938`, branch `feature/mtr-destinadora`, worktree individual. Nenhum deploy, merge, acesso a banco principal ou operação governamental conectada.

## Backend

Python do ambiente individual e PostgreSQL 18 descartável em loopback, porta 55440. Os runners geram nomes aleatórios, limitam as conexões ao banco de teste/manutenção e removem o banco ao terminar. Migrations novas testadas exclusivamente nesses bancos.

| Verificação | Resultado observado |
|---|---|
| `python -B -m fretes.executar_testes_postgresql mtr.testes.test_destinadora` | Execução final: **29/29 aprovados**, 110,367 s; nenhum acesso fora do banco permitido; banco removido |
| `python -B -m fretes.executar_testes_postgresql mtr.testes notificacoes` | **399 cenários**, 686,089 s. 386 passaram; os 13 cenários de ensaio falharam porque o prefixo do runner genérico não atende ao gate legado de banco isolado |
| `python -B -m mtr.executar_testes_postgresql mtr.testes.test_ensaio_api10 mtr.testes.test_leituras_independentes mtr.testes.test_recebimento_ensaio` | Os **13/13 cenários anteriores passaram** no perfil de banco exigido, 54,744 s; banco removido. Proteções e lógica do ensaio preservadas |
| Runner MTR, três cenários dirigidos de perfis após a revisão final | **3/3 aprovados**, 4,700 s. Acrescenta o 30º cenário novo: preparação da geradora por aprovação de piloto sem poder global, preservando o bloqueio da destinadora sem essa capacidade |
| `python -B manage.py makemigrations mtr --check --dry-run` | Sem alterações de modelos pendentes. Aviso esperado: o nome-base fictício não corresponde a um banco existente; nenhuma migration aplicada nele |

Não houve falha funcional remanescente nos cenários exercitados. O runner MTR dedicado foi incluído para reproduzir corretamente o perfil exigido, sem enfraquecer o gate de homologação. Os 29 testes da destinadora e o cenário adicional de piloto cobrem as últimas restrições de responsável por unidade, manifesto já recebido e compatibilidade da preparação existente.

Cobertura nova: papéis por empresa/unidade; autenticidade da sessão; vínculo próprio versus de terceiros; validade, revogação e simulação; responsável verificado e vinculado; consulta inexistente/incompatível; quantidade expedida preservada; vários resíduos; divergência e justificativa; catálogo/tratamento novo; data/fuso; payload protegido; revisão e versão; intenção sem envio; autorização específica; idempotência, concorrência, timeout, reconciliação; congelamento no PostgreSQL; histórico e contador da sidebar.

O cliente de transporte foi exercitado com autenticação e HTTP falsos: API13 GET sem corpo, API14 POST com Decimal numérico exato, callback de autorização antes da escrita, correlação de número, motorista, placa, tratamento, quantidades e resposta de negócio. Nenhuma credencial SIGOR real foi necessária.

## Frontend e build

| Comando | Resultado |
|---|---|
| `npx tsc -p tsconfig.app.json --noEmit` | Aprovado. Corrigida também uma fixture legada sem `matricula`, já obrigatória no tipo de responsável |
| `npx vitest run src/features/mtr src/components/notificacoes.test.tsx src/features/transportadora` | **104/104 aprovados**, 11 arquivos; inclui **13 testes novos** da destinadora, geradora existente, conexão/indicador, emissão, transportadora e notificações |
| ESLint dos arquivos TS/TSX alterados e do harness/config Playwright | Aprovado |
| `npm run build` | Aprovado, 2779 módulos; avisos já existentes de Browserslist e tamanho do bundle |
| `git diff --check` | Aprovado |

## Chrome e responsividade

`npx playwright test --config tests/mtr/playwright.config.ts --reporter=line`: **2/2 aprovados**, 39,1 s, Chrome instalado, larguras **1440 px e 390 px**.

Fluxo: seleção autorizada da destinadora → consulta por número → dados originais → identificação individual → divergência com justificativa → tratamento do catálogo → salvar → revisar explicitamente → intenção sem envio → bloqueio por autorização ausente → autorização exclusivamente fictícia no teste → checkbox/diálogo → resultado identificado como MOCK e campos congelados. Verificados ausência de erro JavaScript, apenas uma chamada de envio fictício e ausência de overflow horizontal. Chamadas fora de loopback são abortadas pelo teste.

A primeira tentativa do navegador esgotou o limite inicial de 30 s no carregamento. Após aguardar os elementos com `domcontentloaded` e configurar limite de 120 s para este ambiente, ambos os cenários passaram. Não se alterou o comportamento da aplicação para mascarar o erro.

Capturas locais em `test-results/execucao-9gpqvd/`, nas pastas dos dois cenários: `destinadora-preparada-1440.png`, `destinadora-mock-1440.png`, `destinadora-preparada-390.png` e `destinadora-mock-390.png`. A captura mobile foi inspecionada visualmente. Essas imagens de teste não entram no build nem no push.

## Situação de entrega

- **Implementado e testado:** consulta/projeção API13, tela por unidade, conferência multirresíduo, revisão, intenção, adaptador API14 MOCK, persistência, auditoria, idempotência, conciliação e notificações.
- **Preparado, sem execução em homologação:** transporte API13/14 real com credencial cifrada da destinadora e URLs fixas. Teste MOCK não comprova recebimento no órgão.
- **Dependente de autorização externa:** evidência e representação ambiental da unidade/responsável, conexão oficial e aprovação privada do manifesto/hash exatos para um único envio. Nenhuma concessão ou configuração real foi criada.
- **Não implementado nesta etapa:** emissão/consulta nova de CDF, inclusão/substituição de resíduos, baixa comercial/logística ou automática de estoque.
- **Publicação:** somente branch funcional nova. Deploy e migrations no ambiente publicado permanecem fora desta execução.

Arquitetura, contratos internos, inventário dos arquivos e procedimento de autorização em [DESTINADORA.md](DESTINADORA.md). Base, commit final e liberação da reserva são registrados no handoff MTR-DESTINADORA-01 do Super Brain.
