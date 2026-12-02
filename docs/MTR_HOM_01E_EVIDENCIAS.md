
# MTR-HOM-01E — Relatório de evidências

## Base e coordenação

A claim MTR-HOM-01E-20261201 foi publicada no Super Brain no commit `93d3c79cdeff16863cb22ccbfbd9bfd5c7510bf5`, após o preflight e o fechamento parcial da retomada 01D. A base de código é `4d5da810bd5ff0628a557d9915bf8942d3f63231`, da correção dos contratos SIGOR. A implementação usa a branch `feature/mtr-hom-01e-aprovacao-operador`. O tratamento ECO-03 inclui revisão das fronteiras de autorização, plano de migration, backup, concorrência e regressão de API10.

A migration pertence ao app MTR e depende da cadeia existente de MTR e do usuário Django. O preflight verificou os escopos declarados e não apontou conflito. A referência remota base `backend-pg` foi verificada em `019f25ea886fdfca26a744026185f9bca6b023b8`.

## Implementação e fronteiras

- A aprovação tem início e fim, aprovador distinto, escopo fixo de revisão e preparação, vínculo individual, unidade, rascunho e versão, e hashes do cenário e das evidências. Uma revogação imutável referencia a decisão original.
- O serviço revalida escopo, versão e vigência na execução da revisão e do preparo e antes de reapresentar um recibo de idempotência. Aprovação, revogação e comandos do piloto se serializam pelo bloqueio da empresa. A chave única e o rollback preservam consistência.
- O comando usa a autoridade explícita do Django, confirmação em terminal pessoal e o guard do PostgreSQL isolado. A decisão de provisionar o aprovador inicial permanece humana. O runbook descreve o procedimento.
- A revisão e o preparo utilizam os endpoints e serviços operacionais existentes. Submissão, concessão API10, despacho, documentos e recebimento continuam sob suas verificações próprias. A aprovação 01E não altera os três campos globais do operador.
- O hash do arquivo comprova a integridade dos bytes. A autoridade e o conteúdo do documento e os papéis vigentes continuam sujeitos à conferência administrativa.

[Procedimento administrativo e comandos](MTR_HOM_01E_APROVACAO_OPERADOR.md)

## PostgreSQL isolado

1. O executor privado verificou host de loopback local, porta, nome do banco e identificador do cluster, sem ler o dotenv do banco principal.
2. O plano continha somente `mtr.0009_aprovacao_operador_homologacao`, para frente. O SQL mostrou duas novas tabelas, chaves e índices, constraints e dois gatilhos de imutabilidade reutilizando a função histórica. Sem atualização de dados comerciais.
3. Um dump privado de 213.832 bytes foi criado e seu índice foi lido com `pg_restore -l`. A migration foi aplicada no banco isolado. Nenhum restore foi executado.
4. O banco isolado informou zero migrations pendentes e zero aprovações, revogações, atribuições diretas, grupos autorizados, staff ativos, superusuários ativos, rascunhos, intenções e concessões API10. O check do Django e a verificação de divergência de migrations passaram.

## Validação

- Rodada focada em aprovação e compatibilidade do responsável declarado no PostgreSQL descartável. 46 testes passaram.
- Regressão de `mtr.testes`, `pedidos.test_fluxo_frete` e `app.test_padronizacao_colunas`. 317 testes executados, 316 aprovados. A única falha, `test_fks_seguem_a_relacao_python_sem_colisoes`, espera 35 relações de módulos comerciais e encontra 36. A execução isolada do mesmo teste no commit base reproduziu a mesma falha. O teste não inspeciona modelos MTR.
- Rodada final de `mtr.testes.test_aprovacao_operador_homologacao`. 13 testes passaram, incluindo o diagnóstico da aprovação vigente antes da revisão e a permanência da API10 bloqueada.
- Cobertura do novo fluxo inclui aprovação válida, renovação, expiração, revogação, sessão com recibo preexistente, autoaprovação, autoridade explícita, divergência de arquivo/cenário, isolamento entre empresas, pessoas e unidades, concorrência, rollback e imutabilidade no SQL. A nova aprovação é insuficiente para solicitar emissão, executar despacho ou acionar operações de documentos.
- A primeira regressão ampla foi descartada após identificar que o nome do banco de testes divergia do prefixo de isolamento esperado pelos testes legados. O executor foi ajustado. A regressão do token de outra empresa também foi corrigida e o teste focado correspondente passou.
- Não houve conexão com o banco principal nem chamada governamental. Git foi usado para coordenação e disponibilização do código para revisão.
