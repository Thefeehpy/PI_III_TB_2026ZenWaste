# Evidências — FIN02-INT03-20261202

## Coordenação e base

- Preflight no Super Brain `origin/main` `6fd7f922936e11717f2b355f9546d1b6b77c32b2`:
  nenhuma claim/conflito. Identidade configurada `codex-greis-win01`.
- HEADs dos PRs conferidos pelo GitHub: #36 `b1672c9`, #38 `cc661cf`, #40 `7d346e9`;
  todos em rascunho, sem merge. `backend-pg` revalidado em `019f25e`.
- Aprovação explícita do plano de composição e PostgreSQL recebida antes de editar.
  Claim publicada em `ee8d2dc3d8f45cf059a692fa38d1c79a631cec58`.
- Worktree nova; composição por `cherry-pick -x` aprovada, sem conflito. Base do diff:
  `80d3c6e6289fe58ac40d7041fe2e5dbb396a3701`.
- `git diff cc661cf feature/fin02-int03-base-greis-20261202 -- BackEnd/mercado`: vazio.
- `git diff 7d346e9 feature/fin02-int03-base-greis-20261202 -- BackEnd/pedidos BackEnd/produtos`: vazio.
  As dependências foram preservadas antes das alterações próprias da ponte.

## PostgreSQL autorizado

Cluster novo PostgreSQL 17, independente dos anteriores:

| Conferência anterior a `django.setup()` | Resultado |
|---|---|
| `pg_controldata` e SQL `system_identifier` | `7714740852970140840` |
| `data_directory` | `PI/.zenwaste-agent/fin02-int03/pgdata` |
| Host/porta | `127.0.0.1:55475` |
| Usuário exclusivo | `finint_owner` |
| Bancos não-template antes dos testes | Somente `postgres` |
| Tabelas em `public` inicial | Zero |
| Bancos autorizados após conferência | `fin02_migracao`, `test_zenwaste_fretes_finint`, manutenção `postgres` |

O aviso de token restrito do Windows no `initdb` foi seguido de conclusão com
sucesso. Identidade, diretório e servidor foram verificados. Configuração offline:
nenhuma leitura/cópia de `.env` ou configuração do banco principal.
O runner verifica identidade/diretório antes de Django e bloqueia conexão fora do
host/porta/usuário/bancos autorizados. O subprocesso FIN-02 confere também identidade
e diretório do perfil da ponte antes de configurar Django; o perfil original continua
disponível para a suíte FIN-02 independente.

## Execuções

No `BackEnd`, com Python do projeto e cluster próprio preparado:

```powershell
python -X utf8 -B -m mercado.testes_ponte_financeira.executar --system-id <ID> --data-dir <DIRETORIO> migration
python -X utf8 -B -m mercado.testes_ponte_financeira.executar --system-id <ID> --data-dir <DIRETORIO> check
python -X utf8 -B -m mercado.testes_ponte_financeira.executar --system-id <ID> --data-dir <DIRETORIO> test mercado pedidos.testes_fin02
python -X utf8 -B -m mercado.testes_ponte_financeira.executar --system-id <ID> --data-dir <DIRETORIO> test mercado pedidos produtos anuncios comercializacao fretes.test_integracao
```

- Migration FIN-02 **existente**: aplicação, reversão e reaplicação aprovadas;
  PKs, campos/referências legados e proveniência desconhecida preservados em dados
  sintéticos. Nenhuma migration nova foi criada pela ponte.
- `check`: nenhum problema; `makemigrations --check --dry-run`: nenhuma mudança.
- Primeira rodada: **119 testes aprovados em 279,684 s**, exit 0. Inclui os primeiros
  16 testes da ponte, 44 FIN-02, 33 INT-03, 21 do motor INT-01 e cinco de sugestões.
- Rodada final ampliada: **347 testes aprovados em 526,789 s**, exit 0. Inclui
  **19 da ponte**, os 33 INT-03, 21 INT-01, 44 FIN-02, 48 contratos FIN-01 e
  regressões de pedidos, estoque, anúncios, comércio, sugestões e integração de fretes.
- Contexto sincronizado em `ee8d2dc`; validador aprovado; nove testes de coordenação
  aprovados em 45,228 s. Nenhuma governança alterada.
- Diff revisado contra a base de composição; `git diff --check` aprovado.
- As rodadas têm casos em comum; não somar como testes distintos.
- Todas as execuções do runner registraram `CONEXOES_FORA_DO_ESCOPO 0`.

Logs completos locais em `.zenwaste-agent/fin02-int03/`; as suítes e fixtures são
versionadas e reproduzíveis sem serviços financeiros externos.

## Aceite exercitado

| Caso em `mercado/testes_ponte_financeira/test_ponte.py` | Prova |
|---|---|
| Mapeamento explícito e versão desconhecida | Nove campos preservados, procedência no fato, sem promoção do booleano; versão não reconhecida recusada. |
| Digest com negociação ORM | Igual ao hash financeiro persistido; equivalência de zeros decimais e IDs; campos ausentes permanecem `null`; alteração de ID, valor ou dimensões diverge. |
| Digest divergente em MOCK | Rejeição `SNAPSHOT_COMERCIAL_DIVERGENTE` anterior à elegibilidade produtiva. |
| Empresa, perspectiva, pedidos selecionados | Interseção obrigatória dos filtros; terceira empresa e perspectiva errada sem evidência; parâmetros de identidade/prova no cliente recusados. |
| Guarda transacional | Leitura interna recusa autocommit, READ COMMITTED e READ WRITE. Entrada pública recusa transação preexistente. Escrita dentro do snapshot falha sem alterar o pedido. |
| Concorrência entre leituras do GET | Estorno commitado por outro worker após a seleção comercial não aparece na financeira do mesmo GET; próxima transação observa posterior/revisão novos. Mesmo PID e único SET antes do primeiro SELECT. |
| MOCK pago e recebido / histórico | Listagem sem indicadores e estado público preservado; histórico não revela série; assinaturas, IDs e referências financeiras não são exportados. |
| Legado, checkpoint incompleto e inbox pendente | Sem evidência produtiva; completude/revisão preservadas e resultados vazios. |
| Duas tentativas confirmadas | Ambas as evidências chegam à política; negociação rejeitada como conflitante, sem escolha de vencedora. |
| Estorno e contestação | Fatos posteriores mantidos no mapeamento, sem desaparecimento por consulta que omite um fato anterior. |
| Material/frete | R$ 20 de material + R$ 500 de frete: obrigação material R$ 20, digest consistente, pedido combinado não promovido a pago. |
| Falha de infraestrutura | `503 CONSULTA_INDISPONIVEL` sanitizado; nenhum fallback para dados demonstrativos. |

A regressão INT-03 preserva os casos positivos produtivos **fictícios**, recebimento
integral, remessas, cancelamentos, estornos, hash, isolamento e contratos públicos.
A FIN-02 preserva os 44 cenários, incluindo concorrência, recuperação de subprocesso,
rollback comercial, limites de retry e material/frete. Não houve ensaio de PSP real.

## Limites e revisão

A ponte opera somente com fonte persistida MOCK e indicadores reais bloqueados.
Não há Mercado Pago, credencial real, HTTP financeiro, Gemini, frontend INT-05,
acesso ao principal, merge ou deploy. O teste fake independente não comprova
procedência produtiva. Recebimento comercial integral continua obrigatório.
O próximo passo é revisão das dependências e da ponte, seguida de nova tarefa
autorizada para integrar na base vigente. Uma fonte produtiva exige prova e revisão
próprias; trocar configuração, preencher booleano ou retirar o bloqueio não é aceite.
