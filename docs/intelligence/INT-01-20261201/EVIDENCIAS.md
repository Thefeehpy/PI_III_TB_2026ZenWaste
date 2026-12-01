# INT-01 — Evidências

Base do produto: `019f25ea886fdfca26a744026185f9bca6b023b8`.
Agente: `codex-greis-win01`; tarefa: `INT-01-20261201`.
Claim publicada: `75b7d060dd5ecceb32e1dad631d5fc750aa86029` no Super Brain.
Escopos: `backend/mercado`, `tests/mercado`, `docs/intelligence`.

## Ambiente e verificações executadas

Windows/PowerShell, Python 3.13.17 da venv preexistente. Worktree exclusiva
`zenwaste-int01-greis-20261201`, sem `.env` copiado. Nenhuma instalação necessária.

| Verificação | Resultado |
| --- | --- |
| Baseline `mercado.tests`, settings `fretes.configuracao_testes` | 5/5 aprovados, zero tentativas de conexão PostgreSQL |
| Primeiro ciclo: `python -X utf8 -B -m unittest mercado.test_intelligence -v` | 20/20 aprovados |
| Validação final de motor e legado com settings offline e guard de conexão | 26/26 aprovados: 21 do motor e 5 existentes; zero tentativas de conexão PostgreSQL |
| Importação/execução do motor em subprocess com importações Django, psycopg2, dotenv, SDK e HTTP bloqueadas | Aprovada em teste; conexão de rede também bloqueada |
| Golden JSON e serialização sem float/NaN | Aprovados em teste |

O comando final equivale a:

```powershell
python -X utf8 -B -m django test mercado.test_intelligence mercado.tests --settings=fretes.configuracao_testes --verbosity=1
```

Na execução registrada, o comando foi chamado por `execute_from_command_line` em
um processo com `psycopg2.connect` substituído por uma função que lança erro. A
contagem final foi zero. Não se executou o settings padrão da aplicação.

## Matriz INT-00 aplicada

| Caso | Cobertura nesta etapa |
| --- | --- |
| T01 | Golden de média/mediana 100→110, variação 10%, volumes 30→20, 10 operações por janela e 90 posições diárias |
| T02 | Limites inclusivos ±2%, alta/queda imediatamente além deles e classificação anterior ao arredondamento |
| T03 | 9/10, 10/9 e 0/10: tendência bloqueada; métricas conhecidas preservadas |
| T04 | Bordas atual/anterior/histórico, UTC, dia local, exclusão de hoje/futuro e meia-noite inexistente histórica |
| T05 | Valores ausentes/zero/negativos/NaN/sNaN/Infinity, float/bool, limites de precisão, gaps e denominador ausente sem divisão |
| T06, parte pura | Cópias de operação contam uma vez; versões conflitantes/invalidas não escolhem arbitrariamente um fato. ORM não exercitado |
| T10, parte pura | kg/t preservam o total; demais grandezas/moedas/contextos/materiais ficam separados. Não há conversão cambial |
| T22, parte pertinente | 5 testes existentes de sugestões com integrações falsas; arquivos de contratos/consumidores não alterados |
| Adicionais | Média aritmética distinta da ponderada, IQR inclusivo sem exclusão, dimensões exigidas ausentes, normalização idempotente, DTOs imutáveis e independência da ordem/contexto decimal ambiente |

## Não executado e limites da evidência

Sem consultas ao banco principal, migrations, PostgreSQL transacional, E2E,
frontend, importação Pink Sheet/PTAX ou chamadas Gemini. Não houve alteração de
interface nem de serviços conectados que justificasse executar suas integrações.
T06 ORM, T07–T09, T11–T21 e homologação real permanecem para os blocos correspondentes.
O motor puro e fixtures não comprovam elegibilidade, privacidade no SQL, pagamento
real ou preços de mercado.

## Revisão e publicação

Somente arquivos novos do motor, testes/fixture e estes dois documentos entram no
commit. As sugestões existentes, app label `market`, modelos e rotas permanecem
inalterados. Publicação exclusivamente na branch funcional própria, sem merge.
O hash do commit, resultado do push e eventual PR serão registrados no handoff
do Super Brain; não se presume publicação antes da confirmação Git.
