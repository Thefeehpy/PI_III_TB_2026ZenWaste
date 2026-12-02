# MTR-HOM-03 — PDF e consulta no ensaio SIGOR HML

O fluxo atende uma intenção independente do perfil de ensaio com emissão confirmada e uma única tentativa registrada. Ele usa a conta HML do snapshot e exige operador individual ativo, vínculo empresarial, unidade e correspondência com a autorização assinada que originou a emissão. O manifesto continua identificado como **HOMOLOGAÇÃO — ENSAIO**, com origem e aptidão simuladas.

## Operação assistida

Use o runtime privado do perfil de ensaio, com o PostgreSQL isolado validado e o cadastro privado, a chave e a credencial configurados. Fixe `MTR_SIGOR_ENSAIO_LOCAL_INTENCAO` ao UUID auditado. Use os valores conferidos no recibo privado para os argumentos abaixo.

```text
python manage.py mtr_leitura_ensaio status --empresa <id> --intencao <uuid> --numero <numero>
python manage.py mtr_leitura_ensaio pdf --empresa <id> --intencao <uuid> --numero <numero>
python manage.py mtr_leitura_ensaio consulta --empresa <id> --intencao <uuid> --numero <numero>
```

- `status` confere o estado e a disponibilidade locais. Pode rodar com sessão PostgreSQL somente leitura.
- Para `pdf`, obtenha a autorização expressa de autenticação e recuperação HML. Fixe `MTR_SIGOR_LEITURA_ENSAIO_OPERACAO=pdf` somente no processo dessa execução. O operador informa a própria senha e confirma `PDF <numero>`.
- Para `consulta`, obtenha outra autorização expressa de autenticação e consulta HML. Fixe `MTR_SIGOR_LEITURA_ENSAIO_OPERACAO=consulta` somente nesse processo. O operador informa a própria senha e confirma `CONSULTA <numero>`.
- Restrinja a saída do processo à conta e ao hostname cadastrados no HML. A API1 autentica antes da leitura. Use apenas a rota API11 do número auditado ou a API20 de consulta por referência. Os clientes reutilizados exercem essas operações consultivas com HTTP POST.
- Remova a variável de autorização ao encerrar o processo. Se a leitura ficar inconclusiva, confira o código sanitizado e obtenha nova autorização antes de outra ida à rede. Um resultado válido já persistido é reutilizado localmente após as verificações.

## Arquivo e interface

A API11 verifica a assinatura PDF, o fim de arquivo e a posição da referência cruzada. O documento validado fica na pasta privada `mtr-hom-03-documentos`, ao lado do cadastro privado e fora do repositório. A pasta privada deve restringir acesso ao usuário do runtime. O evento registra a identidade do manifesto, o SHA-256 e o tamanho. O download na interface depende de sessão individual do operador original, empresa e validação local do arquivo. O comando de recuperação roda no terminal e a interface usa apenas o arquivo local. Após cada operação, use **Atualizar resultado e histórico** no painel.

A API20 usa a referência original e confirma a identidade do manifesto por número, partes e itens do payload. O HML retornou uma lista de um manifesto no envelope. O fluxo independente aceita essa forma e compara a referência devolvida quando presente. Listas com múltiplos registros são inconclusivas. A comparação de massa do ensaio admite a conversão exata entre quilograma e tonelada conforme o catálogo HML, preservando a quantidade física e todos os outros campos. O painel apresenta a consulta como pendente, conferida ou inconclusiva. O histórico armazena somente códigos sanitizados, a identidade da leitura e a dos responsáveis. Um retorno incompatível conserva o estado da emissão original.

## Validação

O fluxo usa os eventos existentes do despacho e dispensa migration. A validação cobre senha e confirmação pessoal, isolamento de empresa, vínculo com a intenção, correspondência de números, PDF textual ou adulterado, reuso de leituras verificadas e regressão das barreiras de emissão e serviços de documentos.
