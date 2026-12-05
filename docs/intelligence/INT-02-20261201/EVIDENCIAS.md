# Evidências — INT-02-20261201

## Coordenação e isolamento

- Preflight no clone autenticado do Super Brain; leitura em camadas OPT-01/ECO-02, com atenção adicional aos riscos de migration/concorrência, sem afirmar alteração automática de modelo.
- Reutilizados auditoria INT-00, handoffs INT-DOC/INT-01 e capítulos 02/03/04 em `dbdeeebdd0f04d2955f0f32bf14e3cfce358e0d5/documentos/matheus_amaral`.
- `backend-pg` remoto reconfirmado em `019f25ea886fdfca26a744026185f9bca6b023b8`; PR 36 aberto/em rascunho. INT-02 não depende dele.
- Claim publicada antes das edições em `84844a95f9967ff6b02eb24ee14c59be02d6bec6`: `backend/mercado`, `tests/mercado`, `docs/intelligence`, `database/migrations`, `infra/dependencies/backend-requirements`. Migration física em `BackEnd/mercado/migrations`, conforme o app Django.
- Worktree/branch exclusivas. `AGENTS.md` e configuração de identidade/exclusões Git apenas locais. Nenhum checkout de outro agente alterado.

## PostgreSQL descartável

Inicializado por `initdb` em diretório novo `.zenwaste-agent/int02/pgdata`, fora do produto versionado. Servidor escutando somente `127.0.0.1:55472`, papel local `int02_owner`, sem credenciais do banco principal.

| Verificação | Resultado |
|---|---|
| PostgreSQL | 17.12 |
| System identifier em `pg_controldata` e `pg_control_system()` | `7714362772932618800` em ambos |
| Diretório | `.zenwaste-agent/int02/pgdata`, mesmo caminho resolvido no cliente e servidor |
| Bancos autorizados após atestado | `postgres`, `int02_migracao`, `test_zenwaste_fretes_int02` |
| Migration inicial | `market.0001_initial` aplicada em `int02_migracao` com schema public vazio |
| Reversibilidade | `market -> zero -> market`, somente após confirmar ausência de séries/execuções/observações |
| Grafo/estado | Django check e makemigrations `market --check --dry-run`, sem divergência |

`mercado.runner_testes` verifica identidade antes de carregar/configurar o Django; restringe `psycopg2.connect` a host/porta/usuário/bancos acima e não lê `.env`. O runner de fretes existente não foi usado porque carrega `.env`; a configuração offline nova reproduz as rotas e os parâmetros necessários aos testes, inclusive a proteção de nome de banco e o atestado MTR de simulação.

Em `BackEnd`, com Python/Django/psycopg2 e openpyxl instalados:

```powershell
python -X utf8 -B -m mercado.runner_testes --pgdata <DIRETORIO_DESCARTAVEL> --system-id <ID_VERIFICADO> --controldata <PG_CONTROLDATA> migrar
python -X utf8 -B -m mercado.runner_testes --pgdata <DIRETORIO_DESCARTAVEL> --system-id <ID_VERIFICADO> --controldata <PG_CONTROLDATA> verificar
python -X utf8 -B -m mercado.runner_testes --pgdata <DIRETORIO_DESCARTAVEL> --system-id <ID_VERIFICADO> --controldata <PG_CONTROLDATA> testar mercado.tests mercado.testes_referencias pedidos.tests fretes.test_modelagem fretes.test_integracao fretes.test_portal_transportadora fretes.test_secoes_auditoria mtr.testes.test_validacoes mtr.testes.test_mvp mtr.testes.test_responsavel_declarado
```

O runner usa porta e nomes fixos exclusivos desta homologação, recusa bancos de terceiros no cluster e recusa a aplicação inicial em schema já populado. O comando `reversibilidade` só aceita histórico vazio. Não usar settings de produção nesses testes.

## Matriz automatizada

Todos os artefatos automatizados são gerados sinteticamente; nenhuma fixture de preço/câmbio real ou credencial foi versionada.

| INT-00 | Evidência executável |
|---|---|
| T11 | Aba por nome, meses/ausências, mês imediatamente anterior, revisão para null, feriado e falta de câmbio; USD preservado |
| T12 | Mesmo hash/parser idempotente, mudança na mesma URL, parser novo, concorrência com conexões reais e hashes iguais/diferentes, cadeia sem bifurcação |
| T13 | HTML, tamanho/expansão ZIP, entidades, conteúdo ativo, redirect, timeout e orçamento de download recusados |
| T14 | Falha após a primeira inserção: rollback completo dos pontos, auditoria preservada, último lote intacto e retry da mesma execução |
| T10 parcial | USD/mt com média mensal de PTAX venda; cobertura incompleta ou calendário divergente mantém USD |
| T22 | Sugestões legadas, pedidos/pagamentos sandbox, auditoria/portal de fretes e MTR simulado nos rótulos acima |
| Integridade adicional | SQL direto não altera série/observação/publicação, auditoria final aceita apenas acréscimo, revisão cruzada e NaN/Infinity recusados |

Resultado final da suíte ampliada: **240/240 aprovados em 206,870 s**: 33 de mercado (28 novos + 5 legados) e 207 regressões de pedidos/pagamentos, fretes e MTR. Django check e conferência models/migration aprovados. Validador de contexto e 9/9 testes do Super Brain aprovados. Não houve teste de frontend/build: nenhum arquivo ou contrato de interface foi alterado.

Iterações: primeiro ciclo direcionado 26/28; asserções corrigidas para o contexto SSL verificador do Python 3.13 e SQL direto (Django rejeita NaN antes do banco). Segundo ciclo direcionado 28/28. A ampliação inicialmente detectou configuração offline incompleta (rotas, nome de banco e atestado/CORS MTR); a recuperação foi feita somente no executor de testes da INT-02. Os testes comerciais/MTR não foram alterados.

Preflight final: `origin/main` do contexto em `93d3c79cdeff16863cb22ccbfbd9bfd5c7510bf5`, duas claims sem conflito (INT-02 desta instância e MTR-HOM-01E de codex-mtr). Clone individual atualizado por fast-forward; nenhum documento de governança modificado.

## Contratos públicos verificados em 01/12/2026

Sem autenticação ou credenciais; artefatos usados apenas para validar formato/transporte, não inseridos em SQL nem incluídos em fixtures.

| Artefato oficial | Bytes | SHA-256 | Resultado do parser |
|---|---:|---|---|
| Pink Sheet mensal | 587760 | `3c8d9d8dbb48342fdbf24777c39a8ce8964cc2fd0958f72f6779e6e4ad99cde2` | 1604 pontos nas duas séries; último mês outubro/2026; edição declarada 03/11/2026 |
| PTAX USD todos os boletins, 03–04/11/2026 | 1866 | `207b030a8e32a4b34aa2d1d01e2c3638afc28bea15f4947a4935c50f448f0ebb` | Dois fechamentos de venda, preservando as datas econômicas |

Os dois downloads também passaram pelo transporte Python final com TLS padrão, retornando os mesmos tamanhos/hashes. A limitação anterior de certificado local não se reproduziu nesta configuração; nenhuma verificação TLS foi desativada.

Fontes primárias: [Commodity Markets](https://www.worldbank.org/en/research/commodity-markets), [XLSX consultado](https://thedocs.worldbank.org/en/doc/74e8be41ceb20fa0da750cda2f6b9e4e-0050012026/related/CMO-Historical-Data-Monthly.xlsx), [termos dos datasets](https://www.worldbank.org/ext/en/legal/terms-conditions/datasets), [catálogo PTAX/ODbL](https://dadosabertos.bcb.gov.br/dataset/dolar-americano-usd-todos-os-boletins-diarios), [metadata OData](https://olinda.bcb.gov.br/olinda/servico/PTAX/versao/v1/odata/$metadata).

Licença de redistribuição das séries de terceiros do Pink não foi certificada: publicação bloqueada na definição. Não foi homologado um calendário de câmbio real. Esses limites são explícitos no [relatório](RELATORIO.md).

## Publicação

Commit, PR de rascunho e resultado do `brain.py finish` ficam no handoff oficial `handoffs/2026-12/INT-02-20261201-codex-greis-win01.md` do Super Brain. Nenhum merge ou deploy. O servidor descartável foi encerrado após as verificações, preservando o diretório local para inspeção.
