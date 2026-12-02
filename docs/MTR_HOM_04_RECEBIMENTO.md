# MTR-HOM-04 — Recebimento ambiental do ensaio independente

O recebimento exige intenção de ensaio confirmada, PDF íntegro, consulta conferida e unidade do destinador correspondente à conta e à identidade autorizadas. O procedimento vale no runtime com PostgreSQL isolado. O manifesto mantém sua emissão, referência, dois hashes de origem e PDF.

## Preparação local

Use a conta individual do operador do ensaio. Confirme no portal HML a capacidade de receber pela unidade destinadora. Registre no terminal a data com fuso, motorista e placa declarados, o próprio nome tal como cadastrado no SIGOR, a unidade e a quantidade no manifesto consultado e a quantidade efetivamente recebida no ensaio. Para quantidades diferentes, inclua a justificativa.

Use a quantidade e unidade do MTR tal como apresentadas pelo SIGOR no recebimento. O catálogo HML atribui código 2 a quilograma e 3 a tonelada. O runtime verifica equivalência física exata com o payload assinado da emissão. O manual da API14 exige a combinação original de código do resíduo, quantidade e tratamento da operação no SIGOR. [Manual CETESB, API14](https://cetesb.sp.gov.br/aguas-subterraneas/wp-content/uploads/sites/38/2021/03/SIGOR-MTR-Manual-de-Integracao-Web-Service.pdf#page=15)

```text
python manage.py mtr_receber_ensaio status --empresa <id> --intencao <uuid> --numero <numero>
python manage.py mtr_receber_ensaio preparar --empresa <id> --intencao <uuid> --numero <numero>
python manage.py mtr_receber_ensaio receber --empresa <id> --intencao <uuid> --numero <numero>
```

O comando de preparação apenas cria o arquivo privado associado à intenção e calcula o SHA-256 do pedido de recebimento. A execução conectada usa a autorização expressa para o manifesto, conta e dados preparados. Passe o digest aprovado em `MTR_SIGOR_RECEBIMENTO_ENSAIO_CONFIRMADO` somente no processo interativo autorizado. Confirme a senha pessoal e a frase `RECEBER <numero>`. A saída do processo fica restrita a autenticação e API14 no SIGOR HML.

## Resultado

Antes da chamada, uma transação registra a tentativa durável com estado indeterminado. O transporte roda fora da transação. Um resultado comprovado pelo cliente atualiza apenas o recebimento e acrescenta um evento. Queda ou retorno incompatível conservam a tentativa. Repetir o mesmo comando consulta o registro local. Divergências de dados após a primeira tentativa são recusadas.

A resolução de resultado indeterminado depende de consulta específica e autorizada ao estado oficial. Recebimento ambiental HML é um passo do ensaio. Destinação final ou CDF exigem evidência e operação próprias.
