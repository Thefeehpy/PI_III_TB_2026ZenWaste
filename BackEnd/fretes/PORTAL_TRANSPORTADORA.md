# Backend do portal da transportadora

Evolução autorizada em 23/11/2026. Esta etapa acrescenta a API necessária à nova interface. A página React continua demonstrativa até que seu consumo desses endpoints seja integrado; uma falha da API não deve ser substituída por dados fictícios.

## Autenticação e responsabilidades

Todas as rotas exigem o Bearer de empresa já utilizado pelo projeto. O portal e o envio de cotação exigem empresa ativa com o papel `transportadora`. Nenhum novo login, provedor externo ou cadastro de usuário é criado.

A habilitação desse papel já existe na administração de empresas, em seus vínculos de papéis, e no serviço `empresas.servicos.atribuir_papeis_empresa`. O cadastro público mantém seus papéis comerciais atuais; nenhuma conta existente ganha automaticamente o papel de transportadora. Não foi necessário alterar os módulos de empresas ou autenticação.

- A vendedora classifica o frete como `cotar` e convida transportadoras ativas.
- Cada convidada consulta a oportunidade e envia sua própria proposta. A identidade vem da sessão, sem `transportadora_id` no corpo.
- A vendedora aprova uma proposta. O envio da transportadora não contrata o frete.
- A vendedora registra a retirada e a compradora confirma o recebimento, conforme as regras existentes.
- Uma transportadora não recebe propostas concorrentes, outros destinatários dos convites ou eventos de cotação de terceiros. Os valores de referência, CT-e e documentos de recebimento ficam restritos às partes comerciais e à transportadora contratada.

## Convites enviados pela vendedora

`POST /api/fretes/{id}/convidar-transportadoras/`

Cabeçalhos: `Authorization: Bearer ...`, `Content-Type: application/json`, `Idempotency-Key: ...`.

```json
{"transportadoras_ids": [12, 34]}
```

Aceita de 1 a 50 IDs distintos, todos de transportadoras ativas. As partes comerciais do próprio frete não podem ser convidadas. Exige frete `em_cotacao`, na modalidade `cotar`. Uma lista inválida é revertida por inteiro. Novos envios não duplicam convites existentes. A resposta é o detalhe do frete, com `convites` visíveis conforme a participação da sessão.

O diretório existente `GET /api/fretes/transportadoras/?busca=...` permite selecionar as empresas na futura integração da tela da vendedora. Criar o convite não envia e-mail ou outra comunicação externa.

## Proposta enviada pela transportadora

`POST /api/fretes/{id}/enviar-cotacao/`

Usa os mesmos três cabeçalhos, incluindo `Idempotency-Key`.

```json
{"valor": "1250.00", "prazo_dias": 2, "observacao": "Coleta mediante agendamento."}
```

- `valor`: decimal em texto, maior que zero, até 12 dígitos totais e duas casas decimais.
- `prazo_dias`: inteiro entre 1 e 365.
- `observacao`: opcional, até 500 caracteres.
- Campos extras, como `transportadora_id`, `aprovada` e `convite_id`, são rejeitados.

Exige convite para a própria sessão e frete ainda disponível para cotação. Uma transportadora com proposta existente nesse frete não pode enviar outra por esse comando. A chave repetida com o mesmo conteúdo confirma a gravação original, inclusive após aprovação; a mesma chave com conteúdo diferente retorna conflito. Duas requisições simultâneas não criam duas propostas.

O endpoint antigo `POST /api/fretes/{id}/cotacoes/`, utilizado pela vendedora para registrar propostas, foi preservado. Ele continua exigindo gestão comercial; transportadoras usam o novo comando.

## Consulta paginada do portal

`GET /api/fretes/portal-transportadora/`

| Parâmetro | Comportamento |
| --- | --- |
| `secao` | `oportunidades` (padrão), `cotacoes`, `contratados` ou `historico`. |
| `pagina` | Inteiro positivo; padrão 1. |
| `tamanho_pagina` | De 1 a 100; padrão 10. |
| `busca` | Referência do pedido, UUID completo do frete, origem, destino, material ou nome da vendedora. Busca textual sem distinção de maiúsculas/minúsculas. |
| `material` | Correspondência exata com um dos materiais da seção. |
| `entrega_ate` | Data ISO `AAAA-MM-DD`, inclusiva; exclui fretes sem previsão. |

A resposta contém `resultados`, `paginacao`, `materiais` e `indicadores`:

```json
{
  "resultados": [],
  "paginacao": {"pagina": 1, "tamanho_pagina": 10, "total": 0, "total_paginas": 1},
  "materiais": [],
  "indicadores": {
    "aguardando_cotacao": 0,
    "propostas_em_analise": 0,
    "fretes_contratados": 0,
    "recebimentos_pendentes": 0
  }
}
```

Cada resultado preserva os campos da listagem existente de fretes e acrescenta:

- `cotacao_propria`: a proposta aprovada da sessão, sua proposta mais recente quando nenhuma foi aprovada, ou `null`; valores decimais em texto. Isso preserva a referência correta para registros antigos com mais de uma proposta.
- `situacao_cotacao`: `em_analise`, `aprovada`, `nao_selecionada`, `cancelada` ou `null`.
- `retirada_registrada`: booleano para fretes atribuídos à sessão; `null` para processos não contratados com ela.
- `pode_enviar_cotacao`: booleano calculado por convite, existência de proposta e situação atual.

As seções têm estes critérios:

| Seção | Conteúdo |
| --- | --- |
| Oportunidades | Convites próprios, modalidade `cotar`, frete em cotação, sem proposta própria. |
| Minhas cotações | Fretes em cotação que já possuem proposta própria. |
| Contratados | Fretes atribuídos à sessão, não cancelados e ainda sem recebimento confirmado. Inclui contratação direta, sem proposta artificial. |
| Histórico | Fretes atribuídos recebidos/cancelados e propostas próprias que não foram selecionadas ou foram canceladas. |

O histórico considera o recebimento físico, mesmo com auditoria ainda divergente. `situacao` e `divergencia_aberta` continuam disponíveis para apresentar a pendência separadamente. Uma proposta não selecionada não representa transporte executado pela sessão.

Os quatro indicadores abrangem os dados autorizados, independentemente da seção, filtros e página. `recebimentos_pendentes` conta somente fretes atribuídos, já retirados e ainda não recebidos. `materiais` contém os materiais da seção antes dos filtros. As contagens não se multiplicam pelo número de convites ou propostas.

## Erros e segurança

- `401`: sessão ausente, inválida ou empresa inativa.
- `403`: papel ou participação não autorizada.
- `404`: frete não acessível à empresa.
- `400`: contrato inválido, chave ausente ou página fora do intervalo.
- `409`: situação incompatível, proposta já enviada ou chave reutilizada com outro conteúdo.

O serviço mantém a ordem de locks existente: empresa autora, Pedido quando houver e Frete. Os comandos gravam alteração e histórico na mesma transação. O banco garante um convite por par frete/transportadora e uma resposta vinculada por convite. A administração dos convites é somente leitura.

## Migration e implantação

`0004_convitecotacaofrete_cotacaofrete_convite_and_more` cria `ConviteCotacaoFrete` e acrescenta um vínculo opcional de convite em `CotacaoFrete`. As propostas antigas continuam com `convite = null`; não há regravação de cotações, backfill de convites ou alteração em estoque, pagamentos, pedidos ou MTR.

A migration não foi aplicada ao banco principal nesta etapa. Ela deve ser incluída no procedimento de implantação do backend antes de disponibilizar a API atualizada. Reverter a migration remove os novos convites e seus vínculos; por isso, o rollback precisa considerar os dados criados após a implantação.

## Validação

Resultado desta implementação:

- 96 testes do módulo `fretes` aprovados, incluindo 20 testes novos do portal.
- 4 testes de `app.test_padronizacao_colunas` aprovados após adaptar a verificação histórica ao schema de cada migration. A API é exercitada somente depois de migrar para o estado atual; dados, PKs, relações, índices e as 180 renomeações anteriores continuam verificados.
- `makemigrations --check --dry-run` sem mudanças pendentes de models.
- Migrations reais executadas em PostgreSQL 18.7 local e isolado; avanço e reversão preservam as cotações legadas. Nenhum banco principal foi conectado ou migrado. Os bancos descartáveis foram removidos e os clusters encerrados.

Evidências locais ignoradas pelo Git: os 96 testes de fretes constam em `test-results/carrier-backend-cluster-3fa836a3c300/django-tests.log`; os 4 testes de compatibilidade, em `test-results/carrier-backend-cluster-aa1341322697/django-tests.log`. O primeiro log inclui as falhas do teste histórico antes de sua correção; elas foram resolvidas e verificadas na segunda execução. O código de produção de fretes não mudou entre essas duas verificações.

Os testes de contrato, isolamento, persistência, concorrência e avanço/reversão da migration estão em `test_portal_transportadora.py`. Executar junto à regressão existente, usando PostgreSQL descartável:

```powershell
python -B -m fretes.executar_testes_postgresql fretes app.test_padronizacao_colunas
```

O executor exige as variáveis PostgreSQL de desenvolvimento, cria um banco aleatório, bloqueia conexões ao principal e remove o banco de teste ao terminar. Não use `manage.py migrate` no banco principal para validar esta alteração.
