# INT-05 — Primeira interface navegável

Entrega de frontend em 02/12/2026 pelo agente `codex-greis-win01`.
Base final: `backend-pg` em `cc201cefe28404e5ff2be86dc70ce175a3df0a62`.
O preflight iniciou em `019f25ea886fdfca26a744026185f9bca6b023b8`; a
integração concorrente do MTR (#39) não sobrepôs arquivos desta entrega. Somente
a branch própria foi atualizada por rebase antes da publicação.
Branch: `feature/int-05-interface-greis-20261202`.

## Abrir e testar

No diretório desta branch/worktree, com as dependências instaladas:

```powershell
npm run dev -- --host localhost --port 8080 --strictPort
```

Abra **http://localhost:8080/market-intelligence**. Em **Modo de visualização**,
selecione **Demonstração · dados fictícios**. Não é necessário login para a
demonstração. O aviso amarelo identifica a empresa e os dados fictícios.
Alterne compras/vendas, categoria, unidade e material. O recorte de 30/60/90 dias
afeta somente gráfico e tabela; os períodos estatísticos continuam os da API.
O seletor **Cenário de demonstração** permite testar amostra insuficiente,
dados não comparáveis, espera financeira, vazio, erro e carregamento.

O modo inicial é conectado. Uma falha nunca ativa demonstração. No build de
produção, a opção é removida e os geradores de fixtures não são empacotados.
`build:dev` é um build de desenvolvimento e permite demonstração.

## Implementação

- `src/pages/MarketIntelligence.tsx` compõe a tela usando a sessão existente.
- `src/features/inteligencia-mercado/` contém contrato, cliente, hooks,
  apresentação, gráficos Recharts e fixtures isoladas de desenvolvimento/teste.
- Seções: visão geral (perspectiva de compras da própria empresa), compras,
  vendas, ofertas, referências externas e interpretação. Sem média global
  misturando materiais, unidades ou perspectivas.
- Filtros de categoria/unidade/material atuam somente nas séries já carregadas.
  A tela informa essa restrição e oferece carregamento da próxima página.
- Moeda, unidade, amostras, fonte, períodos, metodologia e limitações acompanham
  os dados. Lacunas continuam ausências; pontos isolados são visíveis.
- As abas e os controles funcionam por teclado. A alternativa textual contém
  datas, média e número de operações; a tabela permite rolagem por teclado.
- Ofertas e interpretação exibem indisponibilidade de contrato. Referências
  externas preservam os bloqueios de licença e cobertura cambial, sem publicar
  preços ou converter USD para BRL.

## Contrato e dependências em revisão

Implementação independente a partir de `backend-pg`, sem incorporar os PRs:

| PR | HEAD consultado | Dependência |
| --- | --- | --- |
| [#37](https://github.com/Thefeehpy/PI_III_TB_2026ZenWaste/pull/37) | `0f09820f1c3e977760403d59f73d9c39fb536a58` | Fontes externas; sem endpoint de publicação consumível nesta versão |
| [#38](https://github.com/Thefeehpy/PI_III_TB_2026ZenWaste/pull/38) | `cc661cfdd555721e4dbb6b2fcca28752b8c4a17d` | Contratos de indicadores/histórico INT-03, empilhados na INT-01 |
| [#41](https://github.com/Thefeehpy/PI_III_TB_2026ZenWaste/pull/41) | `01785b1917ca27607358207c7ae5403af1fe3bfa` | Ponte financeira e bloqueio de fonte MOCK |

Os três foram observados abertos e em rascunho. A interface precisa de uma API
compatível com esses contratos para dados conectados; sua existência em
`backend-pg` não é presumida. O frontend não comprova procedência produtiva:
essa responsabilidade continua no gate financeiro/comercial server-side.

Cliente GET autenticado pelo `cliente-http` existente:

```text
/api/market/intelligence/?origem=interno&perspectiva=comprador|vendedor&limit=20[&cursor=...]
/api/market/intelligence/series/{serie_id}/history/?origem=interno&perspectiva=comprador|vendedor
```

Cursor e ID são opacos/assinados, encaminhados com codificação sem interpretação.
Não são inventados filtros de data, categoria ou unidade na API. O cliente
valida o envelope v1, a perspectiva, o digest, as métricas e os estados.
Histórico e páginas adicionais devem compartilhar o digest da consulta;
divergência fecha a apresentação e pede atualização.

Trocar empresa/sessão/perspectiva invalida imediatamente os dados. Cancelamento
de requisições, identidade da consulta e token impedem aplicação de respostas
atrasadas. O cliente também elimina resultados se a resposta declara espera
financeira ou limitações `DEPENDENCIA_FIN02`, `PROVENIENCIA_REAL_NAO_COMPROVADA`
ou `MOCK`. Os estados públicos da API continuam preservados.

## Compatibilidade e limites

O serviço/hook legado de mercado e sugestões de anúncios permanecem intactos.
Uma expectativa do teste de integração da página foi atualizada para o novo
endpoint. Nenhuma alteração de backend, migrations, banco, pagamentos, Gemini,
frontend comercial/financeiro/MTR/ESG, dependência ou configuração compartilhada.

Não houve validação contra uma API INT-03 real. Todos os testes do modo
conectado usaram interceptações com fixtures sintéticas; isso não comprova
pagamento real nem libera indicadores produtivos. A demonstração é apenas uma
ferramenta de teste da interface. A próxima etapa é revisar as dependências e
validar o contrato com a API integrada, mantendo o bloqueio com fonte MOCK.

Resultados e capturas: [EVIDENCIAS.md](EVIDENCIAS.md).
