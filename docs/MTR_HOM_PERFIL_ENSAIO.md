
# Perfil local de ensaio SIGOR HML

O comando `mtr_ensaio_api10` usa a intenção independente já preparada. O operador do snapshot, com aprovação 01E vigente, confirma pessoalmente uma tentativa no SIGOR HML. A confirmação cria um evento próprio, assinado e imutável. O procedimento usa o estado, a referência e os hashes existentes e preserva o payload. A autorização de ensaio não cria solicitação ou concessão segregadas e não concede poderes globais.

## Uso no isolamento

O perfil depende de execução local, PostgreSQL validado pelo identificador do cluster, banco dedicado de homologação em loopback, configuração de desenvolvimento e `MTR_SIGOR_ENSAIO_LOCAL_INTENCAO` igual ao ID exato. O gate também exige o contexto da execução do comando. A variável sozinha não habilita a aplicação web. O perfil é independente da autorização rigorosa 02. Uma intenção que já possui habilitação segregada, solicitação ou concessão não pode migrar para o ensaio por este comando.

Use o runtime privado validado, com o cadastro da API10, o executor, a fonte privada de credencial e a chave API10. O diagnóstico mostra a estrutura efetiva e o escopo sem carregar a credencial ou a chave para abrir a rede.

```text
python manage.py mtr_ensaio_api10 diagnosticar --empresa <id> --intencao <uuid>
```

Depois de obter autorização externa específica para transmitir essa intenção, use `enviar` no terminal do operador. O executor assistido pode reutilizar o SHA-256 mostrado no diagnóstico e passá-lo no argumento `--escopo-sha256`, sem edição de JSON. O operador informa a senha pessoal e confirma `DESPACHAR <referência>`. A vigência é de 1 a 15 minutos. O manifesto de liberação é montado em memória para esse processo. A presença do arquivo de credencial, da chave ou da aprovação 01E isoladamente não autoriza envio.

O perfil não renova a autorização expirada. O transporte continua fora de transação SQL, com destino HML fixo e tentativa única persistida antes da chamada. A falha incerta conserva a referência. Consulte o estado antes de qualquer retomada. O retorno confirmado é **HOMOLOGAÇÃO — ENSAIO**. A origem e a aptidão declaradas são simuladas e o ensaio não comprova licença.

## Evidências desta mudança

Preflight e claim MTR-HOM-02-ENSAIO-20261202 no Super Brain. Base de código MTR-HOM-02 em b1cd3faa76f371de8bcbb65b4b906ca9d12b2444. Passaram 48 testes do perfil, da API10 segregada, dos fluxos operacionais e dos documentos em PostgreSQL descartável e sem transporte conectado. O check do Django e a verificação de migrations passaram. A leitura da intenção persistente mostrou estado PREPARADA, nenhuma habilitação segregada, solicitação, concessão ou tentativa. A implementação dispensa migration.

## Passos seguintes da integração

Primeiro comprove a emissão pelo estado confirmado e pelo número recebido. O PDF e o recebimento existentes são ligados a frete. O ensaio independente exige tratar o PDF e a consulta pelo número ou referência da mesma intenção antes de validar o recebimento e a jornada comercial. O perfil de emissão não concede autoridade para essas operações. A consulta de um resultado indeterminado segue o procedimento consultivo da API20, sem disparar outro POST de emissão.
