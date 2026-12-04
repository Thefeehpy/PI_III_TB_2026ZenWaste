# MTR-FINAL-01 — Entrega para revisão

## Validação por ambiente

| Ambiente | Evidência |
|---|---|
| Acadêmico e integração local | PostgreSQL descartável, pagamento sandbox, transporte falso, navegador com o frontend compilado e testes de autorização e isolamento. O teste da jornada comercial usa uma fixture de emissão para exercitar as etapas posteriores ao despacho. |
| SIGOR HML | Emissão única da intenção independente, PDF privado validado e consulta conferida foram comprovados nas etapas anteriores. A API14 consumiu uma tentativa e devolveu erro no manifesto, com validação positiva do item. Uma consulta API20 autorizada identificou a operação e não comprovou recebimento. O estado local permanece indeterminado. |
| Produção | Depende de aceitação, credenciais, permissões, ambiente e janela de operação próprios. O modo de ensaio é restrito ao PostgreSQL isolado e HML. |

## Operação no ZenWaste

Use a fila de MTRs para separar cargas, rascunhos e histórico. A busca e os filtros por atualização, situação e operação são aplicados antes da paginação. O detalhe acompanha revisão, emissão, documento, transporte e recebimento. O link para o frete abre entrega e confirmação comercial. O recebimento ambiental independente permanece na sessão assistida do destinador. O PDF do ensaio exige a conta pessoal do operador. Na jornada com frete, o formulário ambiental aguarda a confirmação comercial e autentica a conta individual da destinadora. Se o resultado ficar inconclusivo, acompanhe a situação registrada.

A confirmação do recebimento ambiental e a evidência de destinação final têm responsabilidades e dados próprios. O contrato proposto de leitura ambiental define origem, elegibilidade e deduplicação para ESG e Inteligência de Mercado. A aceitação do contrato pelos consumidores e a exposição de um endpoint ficam para integração dedicada.

## Runbooks

- [Recebimento independente e tratamento de resultado incerto](MTR_HOM_04_RECEBIMENTO.md)
- [Jornada comercial e dependências do sandbox](MTR_HOM_05_JORNADA.md)
- [Consulta e disponibilização do PDF privado](MTR_HOM_03_DOCUMENTO_CONSULTA.md)
- [Projeção ambiental proposta](MTR_CONTRATO_LEITURA_ESG.md)

A diferença desta sprint começa no checkpoint MTR-HOM-03. A proposta de revisão contra backend-pg inclui a série MTR anterior ainda não integrada. A jornada comercial conectada requer cenário próprio, participantes HML conferidos, credencial da unidade recebedora e autorizações por operação. A configuração do ensaio independente comprova apenas a conta usada naquele piloto.

## Retomada em outra máquina Windows

Clone os dois repositórios em diretórios separados e sincronize as referências. Use a branch de trabalho da sua frente e o checkpoint indicado no Super Brain. A worktree do ensaio pode ser recriada diretamente do commit da implementação que foi usado no runtime.

```powershell
git clone https://github.com/Thefeehpy/PI_III_TB_2026ZenWaste.git zenwaste_codigo
git clone https://github.com/MatheusSantosAmaral/zenwaste-context.git zenwaste-context
git -C zenwaste-context fetch origin main
Push-Location zenwaste-context
python scripts/brain.py preflight
Pop-Location
git -C zenwaste_codigo fetch origin backend-pg feature/mtr-final-01 docs/checkpoint-transferencia-01
git -C zenwaste_codigo switch backend-pg
git -C zenwaste_codigo worktree add --detach ../zenwaste-transferencia origin/docs/checkpoint-transferencia-01
git -C zenwaste_codigo worktree add --detach ../MTR-runtime origin/feature/mtr-final-01
Push-Location zenwaste_codigo
npm ci
npm test
npx tsc --noEmit
npm run build
py -3.12 -m venv BackEnd/.venv
& .\BackEnd\.venv\Scripts\python.exe -m pip install -r BackEnd/requirements.txt
Pop-Location
```

O checkpoint foi auditado com Python 3.12, Node 22 e PostgreSQL 17.12 no runtime MTR. Use o lockfile do frontend e os requisitos do backend. Monte **configurações distintas** para desenvolvimento local e para homologação. Modele os nomes das variáveis a partir de `.env.example` e `docs/sigor-configuracao.exemplo.json`. Os valores devem vir de armazenamento privado. Configure os testes com PostgreSQL descartável conforme [o executor existente](HOMOLOGACAO_FRETE_MTR.md#verificação).

### Restauração da homologação

1. Abra o pacote privado somente em armazenamento criptografado. Compare o SHA-256 do pacote recebido com o do remetente e os hashes do manifesto privado após a extração. Restrinja as ACLs da pasta extraída à conta responsável pelo runtime.
2. Restaure o diretório físico completo do cluster MTR, desde que a origem tenha encerrado normalmente. Use Windows e PostgreSQL 17.12 da mesma arquitetura. Preserve `pgdata`, inclusive WAL, os catálogos de papéis e o identificador do cluster. A cópia física exige um diretório exclusivo vazio no destino. O dump anterior à migração 0009 serve como evidência histórica. Um dump lógico novo seria uma alternativa de recuperação de dados, com novo identificador de cluster e revalidação obrigatória do cadastro isolado.
3. Restaure na mesma raiz privada a configuração isolada, as credenciais protegidas, a chave de verificação original, o recibo, os documentos e os diagnósticos do ensaio. Nos scripts assistidos transferidos, ajuste caminhos absolutos, executáveis e arquivo de credenciais à máquina nova. Mantenha o host de loopback, o bloqueio de rede e as verificações da identidade do cluster. Evite usar o arquivo de configuração do banco de desenvolvimento como configuração do runtime HML.
4. Antes de iniciar o cluster, execute o verificador abaixo a partir da raiz do código. Ele lê o controle local do PostgreSQL e confere o SHA-256 do PDF sem conexão de banco ou SIGOR. Depois inicie somente o cluster isolado, com `pg_ctl`, nos endereços reservados do cadastro privado. Use o auditor local transferido em modo `status` para validar intenção, emissão única, recibo, PDF, consulta, estado indeterminado e a tentativa de recebimento. Substitua o caminho da pasta privada e da instalação pelos caminhos efetivamente restaurados.

```powershell
$privado = Join-Path $env:LOCALAPPDATA 'ZenWaste/MTR-HOM-01-20261201'
$bin = 'C:\Ferramentas\PostgreSQL\17.12\bin'
& .\zenwaste-transferencia\scripts\verificar-transferencia-mtr.ps1 -RaizPrivada $privado -BinPostgreSQL $bin
```

Mantenha o PostgreSQL de desenvolvimento em uma instância separada. Para um backup lógico existente, use `pg_restore --list <arquivo>` para inspecionar o catálogo e restaure em um banco novo com `pg_restore --exit-on-error --no-owner --no-privileges --host 127.0.0.1 --port <porta_isolada> --username <papel_local> --dbname <banco_novo> <arquivo>`, usando uma conexão local explicitamente verificada. Consulte a data e a origem do arquivo antes de tratá-lo como uma cópia atual.
