# Conferência da tela da transportadora

## Integração operacional — 27/11/2026

O portal agora usa autenticação e os endpoints reais de fretes. A vendedora envia convites em **Auditoria de fretes → Detalhes → Cotações**; a transportadora responde em **Oportunidades**. As superfícies, os temas e a organização visual aprovados foram mantidos.

Prova real aprovada em `tests/fretes/convites-cotacoes.spec.ts`, com Django/PostgreSQL descartável e sessões separadas. Capturas em `test-results/comunicacao-test_zenwaste_fretes_e2e_4f3b108a27c7/navegador/convites-cotacoes-convite--03f8d-ão-com-retorno-e-isolamento/`: `vendedora-convites.png`, `transportadora-proposta-enviada.png`, `transportadora-contratada-escuro.png` e `transportadora-historico-mobile.png`. As capturas de convites e contratação foram inspecionadas visualmente; o teste também confirmou ausência de transbordamento no celular, persistência dos temas e fluxo de aprovação. Estes artefatos são locais e ignorados pelo Git.

## Escopo e referências

- Rota: `/carrier/dashboard`.
- Referência aprovada: `C:/Users/tamires/.codex/generated_images/01a20aa3-3699-7f81-accf-5f5ddb70a384/exec-e4590046-9842-495f-88ab-ef620e294497.png`.
- Adaptação escura usada na comparação: `C:/Users/tamires/.codex/generated_images/01a20aa3-3699-7f81-accf-5f5ddb70a384/exec-a32110fb-feda-4ce7-bfc9-02c5c3b14f1e.png`.
- Ajustes solicitados: cores do ZenWaste, superfícies sem branco puro, opção de tema claro e escuro. O tema claro usa verde suave; o escuro usa azul profundo e verde.
- As capturas e testes visuais históricos abaixo correspondem à interface demonstrativa original, com dados fictícios e simulação em memória. A integração atual está descrita acima e em [PORTAL_TRANSPORTADORA.md](BackEnd/fretes/PORTAL_TRANSPORTADORA.md).

## Evidência visual

Artefatos locais em `test-results/carrier-qa-1795478087018/` (diretório ignorado pelo Git):

| Evidência | Arquivo |
| --- | --- |
| Referência e implementação lado a lado | `comparison-dark.png` |
| Comparação do painel de cotação | `comparison-detail.png` |
| Desktop escuro e claro | `desktop-dark.png`, `desktop-light.png` |
| Tablet | `tablet-dark.png` |
| Celular e formulário em diálogo | `mobile-dark.png`, `mobile-quotation-dark.png` |
| Verificação do navegador | `browser-check.json` |

A referência escura tem 1487 × 1058 pixels. A implementação foi capturada no mesmo viewport, com densidade 1, oportunidades abertas e formulário preenchido com R$ 1.250,00, prazo de dois dias e observação de agendamento. As capturas completas preservam a altura real do conteúdo; a comparação não redimensiona as imagens. Tablet: 1024 × 900. Celular: 390 × 844. A captura final do diálogo aguarda o término da animação de entrada.

## Resultado da revisão visual

Conferidos: hierarquia do título e indicadores, navegação lateral, lista e painel lado a lado no desktop, formulário empilhado no tablet, cartões e diálogo no celular, contraste e campos nos dois temas. Logo e tipografia usam os arquivos e fontes do projeto. No modo claro, as superfícies são verdes suaves em vez do branco da prévia original, conforme solicitado.

| Severidade | Achado inicial | Correção e conferência |
| --- | --- | --- |
| P2 | Utilitários globais sobrescreviam os estilos da tela e exibiam o menu de celular no desktop. | CSS específico carregado após os estilos globais, com seletores limitados ao portal. Desktop final sem o botão móvel. |
| P2 | Espaçamento e resumo do painel alongavam desnecessariamente o formulário. | Resumo e campos compactados, rota em linha e layout responsivo ajustado. A ação principal fica visível no diálogo de 390 × 844. |

Sem achados visuais P0, P1 ou P2 abertos nas capturas finais. Não houve erro JavaScript na sessão de captura nem transbordamento horizontal no celular.

## Validação funcional da fase demonstrativa

- Build de produção, verificação TypeScript e ESLint dos arquivos alterados aprovados. O build mantém os avisos de tamanho de bundle e de atualização do Browserslist do projeto.
- Vitest: 9 testes aprovados em `src/features/transportadora/transportadora.test.tsx` e `src/pages/demonstracoes-r1.test.tsx`.
- Playwright: 4 testes aprovados em `tests/carrier/dashboard.spec.ts`, contra o build de produção. Conferem persistência do tema, fundo claro sem branco puro, busca, filtros, paginação, cotação sem escrita HTTP, ausência de contratação automática, menu móvel, diálogo e Escape.
- A cotação é identificada como simulação, não contrata frete e reinicia ao recarregar a página.
- Aprovação da cotação continua atribuída à vendedora e recebimento à compradora; a tela distingue acompanhamento físico de auditoria.

Resultado desta fase histórica: aprovado para a interface demonstrativa. A integração posterior com os endpoints reais foi validada separadamente, conforme a seção “Integração operacional” no início deste documento.


## MTR-CONEXAO-UX-02 - 07/12/2026

### Referencias e comparacao

Mockups aprovados: exec-db2a98e5-a18c-4650-b7b5-7e092545ae5b.png (operacao), exec-0f54a979-2ffe-45b1-817d-21df986e9ce4.png (conexao) e exec-1de71efe-0fee-4e65-b316-18bbcbd74475.png (dados ambientais), em C:/Users/Ryan/.codex/generated_images/01a246c1-d063-7691-98a4-0ede96c99d43/. Fontes: 1487x1058 pixels. Chrome desktop: viewport 1487x1058, deviceScaleFactor 1. Capturas fullPage preservam a altura real; sem esticar ou normalizar a tipografia. Referencia e implementacao abertas juntas para comparacao, com foco adicional nos formularios, avisos e botoes. Tablet 768x844; celular 390x844.

Evidencias locais: C:/Users/Ryan/Documents/ZenWaste-codex-ryan-win02/mtr-operacao-claro.png, mtr-operacao-escuro.png, mtr-conexao-escuro.png e mtr-dados-mobile.png. Script mtr-ux-browser-qa.cjs no mesmo diretorio. API interceptada, dados ficticios, sem operacao governamental. Animacoes reduzidas na QA para estabilidade de captura; a primeira selecao da fila usa force apos instabilidade de layout do Chrome. Controles novos foram exercitados normalmente.

### Superficies obrigatorias

- Fontes e tipografia: Manrope/Sora existentes, titulos 24/30px e corpo 14px; sem fontes ou dependencias visuais novas.
- Espacamento e hierarquia: cabecalho compacto, quatro etapas, conteudo em duas colunas e empilhamento no celular. Removida repeticao do aviso HML; acompanhamento tecnico recolhido no rodape. Uma acao principal em cada etapa, salvar em variante secundaria.
- Cores: tokens originais claros/escuros, verde primario e aviso amarelo sem alterar a paleta. O tom do cabecalho usa bg-primary/10 em vez do gradiente do mock para preservar o tema real do sistema.
- Imagens: logo real do projeto, sem redesenho; icones Lucide existentes. Nenhum raster novo necessario.
- Conteudo: sem aba Dados da empresa ou novo item Configuracoes. Entrada da conexao no proprio MTR. Dados comerciais somente leitura; identificadores ambientais mascarados. Sem fabricar conexao, perfil habilitado ou autorizacao. Identificacao pessoal adicional e deliberada, pois o contrato existente exige operador individual.

### Interacoes, limites e diferencas aceitas

Chrome conferiu consulta da operacao, ida/volta da conexao sem perder o manifesto, identificacao pessoal, senha limpa apos falha/sucesso, revogacao confirmada pelo backend, dois temas e ausencia de overflow horizontal em 768/390px. Confirmacoes de revisao, idempotencia e gates de emissao existentes preservados. Referencias ficticias de catalogo nao sao apresentadas como aprovacao ambiental. Campos de codigo/procedencia ficam em expansao enquanto nao houver catalogo verificado disponivel no contrato desta branch.

Diferencas intencionais: a operacao e escolhida na fila existente antes da conferencia; estado da conexao nao e inventado no cabecalho; sem cadastro de dados empresariais ou link para portal com URL nao validada. Identidade comercial nao e usada para afirmar papel ambiental. Logo, sidebar e botoes usam os componentes reais do projeto. A ativacao da rede HML e configuracao do cofre permanecem externas; a QA visual nao comprova autenticacao real nem homologacao concluida.

Checklist: layout, campos, contraste dos tokens, ordem de leitura, labels, foco da jornada, estados de erro/loading, responsividade e navegacao conferidos. Sem achados P0/P1/P2 abertos nesta adaptacao. P3: variacoes de densidade e tom em relacao ao mock sao as adaptacoes acima.

final result: passed
