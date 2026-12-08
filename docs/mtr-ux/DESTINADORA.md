# MTR Inteligente — visão Destinadora

## Entrega e base

Tarefa MTR-DESTINADORA-01, branch `feature/mtr-destinadora`, baseada em `05f2938` de `fix/sandbox-frete-render`. Essa base preserva as telas, a emissão HML pela geradora e o indicador de conexão entregues anteriormente. Não integra automaticamente commits da branch compartilhada, não altera a branch de publicação e não faz deploy.

O código existente já fornecia sessão empresarial, responsável individual, vínculos ambientais, cofre SIGOR, referências/revisões, idempotência, notificações e parser API14 de um ensaio por terminal. Faltavam a API13 por número e a jornada da destinadora na interface. A entrega acrescenta essas partes, sem duplicar emissão ou transportadora.

## Implementado

- Seletor Geradora/Destinadora na rota existente `/dashboard/mtr`, conforme vínculos válidos retornados pelo servidor. Um único perfil abre diretamente; ausência ou erro de permissão não libera conteúdo como fallback.
- Destinadora por empresa, documento empresarial e unidade. Vínculo de terceiro declarado numa emissão não autoriza acesso pela outra empresa. O CPF de autenticação permanece dentro da credencial cifrada, sem substituir o CNPJ empresarial.
- Lista de recebimentos consultados e números de emissões confirmadas conhecidos pelo ZenWaste destinados à unidade. Não existe varredura/listagem geral no SIGOR. Pesquisa por número e consulta específica API13.
- Declaração original somente leitura; motorista e placa pré-preenchidos para conferência, vários resíduos, quantidade expedida separada da recebida, justificativa individual para divergências, tratamento original preservado e alteração via `traCodigoNovo` com catálogo SIGOR.
- Salvar, revisar, registrar intenção sem transmitir, autorização específica do projeto, confirmação explícita e tentativa única. Um clique em salvar/revisar/preparar não executa API14.
- Histórico, resumo criptográfico da origem e revisão, snapshot do responsável, recibos, eventos imutáveis e resultado minimizado. HTTP 200 isoladamente não confirma recebimento.
- Falha após claim preserva `INDETERMINADO`; conciliação consulta API13 e não repete API14. Ausência ou divergência continua bloqueando novo envio.
- Sidebar e sino reaproveitam notificações existentes. O contador da destinadora usa registros pendentes e vínculos vigentes; a infraestrutura já atualiza após mutações. Sem dashboard/página de pendências nova.
- MOCK retorna `SIMULADO`, `origem=MOCK` e `confirmado_sigor=false`. Somente transporte real com resposta correlacionada pode registrar `CONFIRMADO`.

## Autorização ambiental e responsável

O seletor é uma projeção, não um cadastro de permissões. Geradora requer vínculo `GERADOR` não simulado, vigente, não revogado, do próprio CNPJ e empresa, com operador ativo apto à revisão. Destinadora exige adicionalmente capacidade de revis?o e `OperadorMTR.verificado_homologacao=true`. Revisão/preparo/envio usam a identidade individual vinculada ao registro ambiental selecionado, com capacidade correspondente; não selecionam automaticamente um usuário Django.

Representação e evidência devem ser verificadas pelo responsável ambiental por meio dos mecanismos administrativos existentes. Esta entrega não cria vínculo, usuário, papel ou verificação para contas reais e não oferece autoaprovação no frontend. Empresas sem vínculo veem uma orientação e acesso à conexão; autenticar no SIGOR continua sem conceder perfil. Antes de futura publicação, conferir os vínculos da geradora já utilizada para que a modalidade continue visível.

As rotas existentes da geradora e da transportadora mantêm seus contratos. O cenário independente com uma empresa/unidade nos três papéis não é propagado para o recebimento: cada consulta confere a unidade e o documento destinatários retornados pelo SIGOR.

## Contratos internos

Todos exigem sessão da empresa, retornam homologação e ficam sob `/api/mtr/sigor/`.

| Método e rota | Contrato |
|---|---|
| GET `perfis-ambientais/` | Vínculos/papéis/unidades autorizados, sem credenciais |
| GET `destinadora/recebimentos/?vinculo_id=UUID&busca=NUMERO` | Registros autorizados e números conhecidos, limitados a 100 por grupo |
| POST `destinadora/consultar/` | `{vinculo_id, numero}`; API13 com credencial da destinadora; importação única por empresa/unidade/número |
| GET `destinadora/tratamentos/?vinculo_id=UUID` | Catálogo consultado com credencial da unidade; não comprova licença ambiental |
| GET `destinadora/recebimentos/UUID/` | Original, conferência, revisão, estado e histórico |
| PATCH `destinadora/recebimentos/UUID/` | `{versao,dados:{data,motorista,placa,observacoes,itens:[{indice,quantidade,tratamento,justificativa}]}}` |
| POST `…/revisar/` | `{versao,confirmar:true}`; confere API13 e catálogo, registra snapshot/hash |
| POST `…/preparar/` | `{versao,revisao_sha256,confirmar:true}`; persiste intenção sem rede de escrita |
| POST `…/enviar/` | Mesmo contrato; HTTPS, autorização privada específica, tentativa durável, API14 fora de SQL |
| POST `…/conciliar/` | `{}`; API13, sem API14 e sem liberar retransmissão |

Mutações de salvar/revisar/preparar/enviar exigem `Idempotency-Key` UUID e `X-MTR-Actor-Token`. O recibo existente em `/api/mtr/comandos/CHAVE/` recupera a resposta perdida; a interface mantém pendência por empresa e unidade, sem armazenar token/senha. Consulta não exige responsável individual e sua importação é idempotente pela identidade ambiental. Conciliação é somente leitura governamental e registra histórico local.

## Contrato externo e limites

[Manual CETESB SIGOR v1.15, APIs 13 e 14](https://cetesb.sp.gov.br/aguas-subterraneas/wp-content/uploads/sites/38/2021/03/SIGOR-MTR-Manual-de-Integracao-Web-Service.pdf#page=15): GET `/retornaManifesto/{manNumero}`, POST `/receberManifestoLote`. Base fixa de homologação já usada no projeto. TLS validado, sem URL de request configurável, redirects, proxies de ambiente ou retry de escrita.

Recebimento simples preserva a identidade original de cada resíduo e não inclui/substitui resíduos. Usa `resCodigoIbama + marQuantidade + traCodigo` originais para correlação. Mudança de tratamento usa `traCodigoNovo`; unidade, classe, estado físico e acondicionamento não são editáveis. Quantidades usam Decimal sem conversão automática de unidades. Data ISO com fuso vira epoch em milissegundos; a interface parte do fuso do navegador. Conciliação confere a data no fuso de São Paulo, responsável, participantes, quantidade, unidade e tratamento.

Situação desconhecida, cancelada ou já recebida impede edição/envio; a consulta continua disponível. Identidades de resíduo duplicadas/ambíguas e respostas sem os dados exigidos falham fechadas. A resposta API14 fica restrita à projeção de confirmação/código e hash do conteúdo, sem guardar corpo bruto governamental ou tokens. A ordem dos itens precisa corresponder à resposta; divergência conserva o resultado indeterminado.

## Preparado, sem execução conectada nesta entrega

Consulta externa depende de `MTR_SIGOR_DESTINADORA_CONSULTA_HML_HABILITADA=true`, conexão cifrada da destinadora e vínculo autorizado. O envio exige também `MTR_SIGOR_DESTINADORA_RECEBIMENTO_HML_HABILITADO=true` e configuração privada `MTR_SIGOR_RECEBIMENTOS_AUTORIZADOS`, um objeto JSON que associa o UUID exato do recebimento ao `revisao_sha256` aprovado. O hash cobre empresa, unidade, número, origem, dados, versão e identidade do responsável. Alterar qualquer parte exige nova revisão/autorização. Não há endpoint de concessão e nada foi habilitado nesta tarefa.

Somente o responsável pelo projeto deve adicionar uma autorização após revisar o manifesto específico. A interface exige checkbox e confirmação adicional. O claim e recibo são gravados antes da chamada; o vínculo, o operador, a conexão cifrada e a autorização são revalidados após a autenticação, imediatamente antes do POST.

Os testes injetam exclusivamente subclasses com `rede_real=false` em `MTR_SIGOR_DESTINADORA_TRANSPORTE`. Nenhuma credencial real, API13 conectada ou API14 conectada foi usada como prova nesta entrega. A homologação governamental depende de execução expressamente autorizada e confirmação no órgão.

## Persistência e compatibilidade

Migration `0012` cria `RecebimentoDestinadora` e `EventoRecebimentoMTR`, com unicidade por empresa/unidade/número e limite de uma tentativa. O antigo `DocumentoHomologacaoMTR` depende de um rascunho próprio de emissão e não armazena conferência/revisão multirresíduo de outra empresa; reutilizá-lo exigiria misturar esses contratos.

Migration `0013` protege no PostgreSQL a origem, os eventos históricos e os dados congelados após uma tentativa. Resultados finais não podem ser reabertos. Ambas são novas e foram aplicadas somente a bancos descartáveis durante os testes, nunca ao Neon ou banco principal. Uma futura publicação requer a revisão e aplicação autorizada dessas migrations.

Não altera estoque, pagamento, entrega logística, emissão da geradora ou interface exclusiva da transportadora. CDF continua separado e não implementado pela nova visão; os contratos legados permanecem preservados, sem emissão automática de CDF.

## Arquivos e validação

- Backend: `mtr/destinadora.py`, `destinadora_contrato.py`, `destinadora_views.py`, `sigor/destinadora.py`, models, rotas e migrations citadas.
- Frontend: `AreaAmbientalMTR.tsx`, `PainelDestinadora.tsx`, `destinadora-api.ts` e entrada em `PaginaMTR.tsx`.
- Notificações: `notificacoes/pendencias.py` e `eventos.py`; sidebar e atualizador existentes reaproveitados sem duplicação.
- Testes: `mtr/testes/test_destinadora.py`, `src/features/mtr/destinadora.test.tsx`, `tests/mtr/destinadora.spec.ts` e harness/config exclusivos de testes. Ajuste da fixture de responsável do teste de emissão para o contrato TypeScript já existente.
- Runner `python -B -m mtr.executar_testes_postgresql`: PostgreSQL descartável exclusivamente local com o prefixo exigido pelo gate legado do ensaio, sem relaxar esse gate. O runner geral de fretes continua inalterado; a execução com seu prefixo genérico não atende o perfil dos testes do ensaio.

Resultados finais, comandos e eventuais limitações de execução são registrados em `EVIDENCIAS_DESTINADORA.md` e no handoff do Super Brain. Nenhum deploy ou merge faz parte desta entrega; somente push da branch funcional.
