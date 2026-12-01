
# MTR-HOM-02 — Relatório de implementação e evidências

## Governança

ECO-03 aplicado pelas mudanças de autorização, concorrência e integração. Preflight sem conflitos, com dependência dos handoffs de prontidão MTR-HOM-02 e da entrega 01E. Claim própria registrada no Super Brain em `be40d166ed9179fd9fcb39b635d66b431eaa7a56`. A worktree separada parte de `96c973516ab4d241761b4f9a80cde591e3e91df5` e usa a branch `feature/mtr-hom-02-autorizacao-api10`.

## Resultado técnico

- As decisões assinadas de habilitação, envio e revogação são fatos privados no histórico imutável do despacho independente. O diagnóstico separa precedência, compatibilidade estrutural da conta e presença da configuração. A autoridade depende de identidade individual e grupo Django específico de API10 HML. A solicitação exige o operador do snapshot e a concessão exige pessoa distinta.
- O fluxo confere o escopo nas transições, no gate de rede e antes de reutilizar o recibo. A liberação de envio tem evidência própria. A tentativa é consumida antes do transporte e o resultado incerto preserva a intenção. No caminho restrito, um bloqueio de sessão PostgreSQL serializa revogação e transporte, fora de transação SQL.
- Detalhe e listagem identificam **HOMOLOGAÇÃO — ENSAIO**. Quando houver número retornado, a tela o identifica como homologação e explica a origem e aptidão simuladas. A projeção é aditiva. O payload e os contratos SIGOR existentes foram preservados.
- Nenhuma migration nova foi necessária. As decisões reutilizam os gatilhos PostgreSQL já instalados de imutabilidade, a solicitação única por intenção, a concessão única por solicitação e a restrição de tentativa única. O fluxo só entra no modo restrito quando há registro de habilitação da própria intenção. O código não modifica os poderes globais dos operadores.

[Procedimento e controles](MTR_HOM_02_AUTORIZACAO_API10.md)

## Testes

| Verificação | Ambiente e resultado |
|---|---|
| Regressão direcionada | 142 testes passaram em PostgreSQL descartável. Incluiu API10, 01E, preparo, SIGOR, documentos e fluxo de frete e pedidos. |
| Suite final da API10 segregada | 13 testes passaram em PostgreSQL descartável. Cobriu autenticação local dos comandos, separação das pessoas, precedência, conta/unidade, adulteração, expiração e revogação, imutabilidade, concorrência, rollback, idempotência, limite de uma tentativa e timeout com transporte falso. |
| Interface MTR | 47 testes Vitest passaram. A checagem TypeScript sem emissão de arquivos também passou. |
| Consistência Django | `check` passou e `makemigrations mtr --check --dry-run` confirmou ausência de divergência. |
| Intenção persistente | Auditoria em transação somente leitura no PostgreSQL isolado identificou estado PREPARADA, referência e SHA-256 originais conferidos, payload reproduzível byte a byte, zero decisões API10 restritas, zero solicitações, zero concessões e zero tentativas. A rede e o gate permaneceram fechados. |

A conexão de auditoria utilizou o perfil isolado, loopback e identificador do cluster conferido. Os testes usaram dados artificiais e transporte falso. A compatibilidade estrutural da conta do piloto foi comprovada no novo diagnóstico, sem abrir credenciais nem verificar o acesso conectado. A configuração auditada segue sem fonte de credenciais carregada, chave API10 ou habilitação. Não houve escrita no banco persistente, chamada SIGOR, solicitação, concessão, emissão, recuperação de PDF, recebimento, merge ou deploy.

## Pendências operacionais

Obter autorização humana específica para a equipe, a finalidade de ensaio, a conta HML e a etapa que se pretende habilitar. Confirmar externamente o vínculo vigente pelos meios autorizados. O provisionamento do concedente, a habilitação específica da intenção e qualquer ativação da rede são etapas futuras e separadas. A publicação desta branch se destina à revisão.
