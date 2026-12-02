# Evidências — INT-03-20261202

## Coordenação e autorização

- Plano técnico aprovado pelo operador antes da implementação. Preflight e regras permanentes/OPT-01 consultados. ECO-03 como diretriz para contratos, pagamentos e isolamento; nenhuma mudança automática de modelo afirmada.
- PR 36: aberto/em rascunho, HEAD b1672c9; PR 37: aberto/em rascunho, HEAD 0f09820. `backend-pg` em 019f25e. FIN-01/6489111 ancestral confirmado; recorte de handoffs/branches e modelos não revelou a persistência FIN-02.
- Claim INT-03-20261202 publicada em `5b18e695a7e9d5b87eff909fe5a7e3bfb3fcabc0` antes das edições. Worktree exclusiva `zenwaste-int03-greis-20261202`; branch `feature/intelligence-indicadores-internos-greis-20261202`, baseada diretamente em b1672c9, conforme aprovado. Nenhum merge/cherry-pick.
- Caminhos de produto alterados somente em BackEnd/mercado e docs/intelligence/INT-03-20261202. Motor INT-01 e arquivos da INT-02 não alterados ou copiados. AGENTS e identidade Git somente locais, ignorados.

## PostgreSQL descartável

Novo cluster `.zenwaste-agent/int03/pgdata`, separado do principal e do cluster INT-02. PostgreSQL 17.12; loopback `127.0.0.1:55473`; papel local `int03_owner`. System identifier **7714653879552681100** conferido em pg_controldata e SQL, com diretório/porta/usuário verificados antes da configuração Django. O runner recusa cluster com bancos extras ou schema public populado.

Banco temporário de cada execução: `test_zenwaste_fretes_int03`, criado vazio e removido pelo Django. Somente migrations já existentes da base são aplicadas nos testes. Nenhuma migration ou tabela da INT-03 foi criada. O runner protege psycopg2.connect contra host/porta/usuário/banco diferentes. Não carrega .env, configurações de produção ou credenciais privadas. O prefixo do banco e atestado MTR preservam as proteções das suítes existentes, incluindo subprocesso de interrupção simulado.

O servidor exclusivo foi encerrado ao concluir os checks; o diretório local permanece para inspeção. Revisão final de AST/escopo/diff aprovada: 17 arquivos, com motor INT-01, pedidos/financeiro, fretes, MTR e requirements preservados em relação à base aprovada.

Em BackEnd, com as dependências existentes:

```powershell
python -X utf8 -B -m mercado.testes_indicadores_internos.runner_postgresql --pgdata <DIRETORIO_DESCARTAVEL> --system-id <PG_CONTROLDATA_ID> mercado pedidos.tests pedidos.test_financeiro fretes.test_modelagem fretes.test_integracao fretes.test_portal_transportadora fretes.test_secoes_auditoria mtr.testes.test_validacoes mtr.testes.test_mvp mtr.testes.test_responsavel_declarado
```

O runner é específico da porta/papel INT-03 e só configura Django depois do atestado positivo. As fixtures financeiras declaram explicitamente evidência fictícia e são injetadas apenas pelos testes; nenhuma consulta PSP/produção é exercitada.

## Resultados

- Regressão ampliada: **310/310 aprovados em 356,745 s** (mercado, pedidos/pagamentos, 48 contratos financeiros, auditoria/portal de fretes e MTR simulado).
- Foco na versão final: **59/59 aprovados em 20,249 s**, com 33 testes novos da INT-03 e os 26 testes de motor INT-01/sugestões legadas. Essa rodada posterior cobre os ajustes finais de discriminação material/frete e digest/replay; as suítes compartilham casos, portanto suas contagens não representam testes únicos somáveis.
- Django check aprovado nas execuções. Validador de contexto e **9/9 testes do Super Brain**, aprovados em 45,159 s. Nenhum teste conectou o principal ou consultou PSP/Gemini/SIGOR real.

Primeira suíte focada: **54/54 aprovados em 51,534 s**, incluindo motor INT-01, sugestões legadas, domínio e API/ORM. Depois, revisão de titularidade e do valor combinado material+frete acrescentou verificações antes da rodada final. Zero falha foi tratada preenchendo procedência real no legado.

| Caso | Evidência |
|---|---|
| Isolamento | A/B/terceira empresa, compras versus vendas, titularidade alterada, fonte recebe somente IDs selecionados, série/cursor alheios recusados |
| Autenticação | Anônimo, token inválido, empresa inativa 401; payload/query não fornece prova de produção, identidade empresarial ou benchmark |
| Procedência | Paid sem prova, mock/homologação, ausência de referência/completude/revisão e conciliação divergente são inelegíveis |
| Conclusão | Recebimento da compradora, datas do pagamento/recebimento distintas, remessas múltiplas, replay, pendência, ressalva e quantidade incompatível |
| Estornos e alterações | Parcial/integral, chargeback, conflito, snapshot modificado e retirada posterior de operação sem reutilizar cursor antigo |
| Material/frete | Pedido combinado de R$520 com material R$20 e frete R$500 mantém preço material R$2/kg; quote sem discriminação não inventa separação |
| Método | Golden 100→110 com 10/10 operações, nove operações insuficientes, kg/t, Decimal, gaps e ausência de qualidade/região sem comparabilidade inventada |
| Duplicidade | Evidência igual não altera contagem/digest; conflitante não escolhe vencedora; remessa repetida não duplica volume |
| Consistência | Escrita durante GET recusada pelo PostgreSQL e revertida; falha sanitizada 503, sem resultado vazio disfarçado ou segredo no body |
| Minimização | Agregados sem IDs privados/contas/recebedores; SELECT não carrega assinatura ou nome; anúncio atual não reinterpreta preço negociado |

Os 240 testes reportados na INT-02 pertencem àquela entrega. A INT-03 testa sua própria base/escopo; este documento não os apresenta como execução atual nem como homologação de produção. Frontend/build não exercitados porque esta etapa não altera interface.

## Limitações verificadas e publicação

- Fonte financeira padrão fechada: resposta aguarda FIN-02, sem preços demonstrativos. Não prova ausência de transações reais no principal, que não foi acessado.
- Dimensões qualidade/região não estruturadas no legado: grupo não comparável, sem inventar equivalência. Retirada própria sem recebimento comercial registrado permanece inelegível.
- Fonte/contrato persistido de resolução de estornos/chargebacks não implementado: sem reinclusão automática. Assinaturas protegem integridade, não confidencialidade.
- Sem novo modelo/migration/dependência, acesso ao principal, Gemini, integração governamental real, alteração de financeiro/MTR ou deploy.
- PR da INT-03 empilhado sobre a branch INT-01. Commit, URL e resultado do brain.py finish no handoff oficial `handoffs/2026-12/INT-03-20261202-codex-greis-win01.md`. Manter PR 36/37 sem merge automático e preservar claims alheias.
