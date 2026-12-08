# SIGOR-MTR — Matriz de contratos de homologação

Base fixa `https://mtrr-hom.cetesb.sp.gov.br/apiws/rest`. A coluna CETESB descreve a referência técnica pública v1.15 de 21/08/2024. O manual do usuário de março de 2026 descreve o portal. A coluna Postman registra apenas método e rota da coleção examinada. A execução histórica foi relatada pelo operador e os resultados atuais se referem às consultas do ZenWaste em 01/12/2026. A coleção não tinha respostas salvas para as operações listadas. [Manual técnico](https://cetesb.sp.gov.br/aguas-subterraneas/wp-content/uploads/sites/38/2021/03/SIGOR-MTR-Manual-de-Integracao-Web-Service.pdf) · [Manual do usuário](https://mtr.cetesb.sp.gov.br/assets/pdf/Manual_MTR_CETESB_20260330.pdf)

## Autenticação e catálogos

As APIs 2–9 usam Bearer obtido pela API 1. No cliente, o GET não leva corpo nem URL configurável. O envelope exige `erro` booleano e `objetoResposta`. Para catálogos, exige lista de objetos ou texto JSON que decodifique em lista. A camada de captura valida códigos e descrições e persiste apenas a projeção fechada. Resíduos preservam código textual e zeros iniciais.

| API e finalidade | Rota e parâmetros | CETESB v1.15 | Postman | Resultado HML e campos pertinentes |
|---|---|---|---|---|
| 1 · token | `/gettoken`, JSON com identificação da pessoa, senha e unidade | POST | POST | POST 200. Envelope e token aceitos em memória |
| 2 · classes | `/retornaListaClasse` | Lista de classes da API 2 | GET | GET 200, 17 itens na 01B. `claCodigo`, `claDescricao` |
| 3 · unidades | `/retornaListaUnidade` | POST | GET | GET 200, 5 itens. `uniCodigo`, `uniDescricao` |
| 4 · tratamentos | `/retornaListaTratamento` | POST | GET | GET 200, 33 itens. `traCodigo`, `traDescricao` |
| 5 · estados físicos | `/retornaListaEstadoFisico` | POST | GET sem URL | GET 200, 4 itens. `tieCodigo`, `tieDescricao` |
| 6 · acondicionamentos | `/retornaListaAcondicionamento` | POST | GET sem URL | GET 200, 16 itens. `tiaCodigo`, `tiaDescricao` |
| 7 · resíduos | `/retornaListaResiduo` | POST | GET | GET 200, 895 itens. `resCodigoIbama`, `resDescricao` |
| 8 · classes por resíduo | `/retornaListaClassePorResiduo/{resCodigoIbama}` | POST | POST | GET 200, 2 itens para `010101` e 2 para `150101`. Campos de classe |
| 9 · acondicionamentos por estado | `/retornaListaAcondicionamentoPorEstadoFisico/{tieCodigo}` | POST | POST com barra duplicada | GET 200, 13 itens para estado `4`, com barra simples. Campos de acondicionamento |

As APIs 3–9 devolveram 405 com POST na 01B, em oito consultas contando os dois resíduos da API 8, e retornaram 200 com GET na 01C. Os resultados da 01C tinham tipo JSON, envelope aceito pelo cliente e código e descrição nas chaves esperadas. O servidor não retornou `Allow` nas respostas capturadas. A normalização da projeção e a persistência foram verificadas com testes locais. O cliente agora usa GET nessas operações, sem fallback. O catálogo geral e as duas relações técnicas consultadas não conferem permissão do empreendimento ou aprovação ambiental.

## Manifestos

| API | Método, rota e entrada | Resposta e validação | Evidência e situação |
|---|---|---|---|
| 10 · emitir | POST `/salvarManifestoLote` na CETESB e no Postman. Array de um manifesto com referência, responsável, participantes e um resíduo no fluxo independente | Envelope `respostaApiwsManifestoDTO`. Confirmar referência original, número e resultados coerentes de manifesto, participantes e resíduo | Requisição e JSON históricos descritos pelo operador, com quantidade 5,5 t. Fixture sanitizada cobre número nacional, `codigoGerado: 0`, gerador e opcionais nulos. Nenhuma emissão nova |
| 11 · baixar PDF | POST `/downloadManifesto/{manNumero}` no Postman e no cliente. O manual público indexado descreve a resposta, com método e rota integrais ainda pendentes de confirmação oficial | PDF do número confirmado ou resposta de erro. O cliente testa a estrutura mínima do PDF e o fluxo ligado ao frete protege armazenamento e acesso | Operador informou que o número registrado no Postman corresponde ao PDF histórico de 08/11/2026, de 10,5 t. É um manifesto distinto da resposta JSON da API 10. O PDF histórico não comprova os cabeçalhos originais. Nenhum download novo |
| 13 · consultar por número | GET `/retornaManifesto/{manNumero}` no manual. Ausente na coleção | Objeto com número, situação, participantes e dados do resíduo | Cliente e projeção da destinadora implementados com validação de empresa/unidade e testes MOCK; sem consulta conectada nesta entrega. [Fluxo Destinadora](mtr-ux/DESTINADORA.md) |
| 14 · receber | POST `/receberManifestoLote` no manual e no cliente. Lote com número, dados e quantidade recebida | Resultado por manifesto e item, cuja aceitação depende do conteúdo | Interface e persistência multirresíduo acrescentadas; parser existente reaproveitado. Intenção, revisão e autorização privada específica antes da tentativa. Testes MOCK; nenhum recebimento governamental executado |
| 20 · conciliar | POST `/retornaManifestoSeuCodigo` no manual e no cliente, com `suaUnidade` e `seuCodigo` no JSON | Objeto de manifesto compatível com o contrato 13. A conciliação exige correspondência com a intenção e mantém resultado inconclusivo sob proteção | Ausente na coleção. Método, payload privado e interpretação cobertos por testes locais. Sem chamada atual |

A API 12 está fora do escopo. As permissões de emissão, documentos e recebimento permanecem independentes da mudança de métodos dos catálogos. O painel atual oferece o download para manifestos vinculados a frete. A validação conectada da API 11 fica reservada à MTR-HOM-03.

## Cobertura

- Métodos, rotas, ausência de corpo em GET, autenticação POST, API 20 POST, sanitização de 405 e projeção de catálogo em [testes de integração SIGOR](../BackEnd/mtr/testes/test_sigor_preparacao.py).
- Resposta histórica sanitizada e rejeição de divergências, ausência de número e de referência em [testes de preparação final](../BackEnd/mtr/testes/test_preparacao_final.py).
- PDF e recebimento simulados em [testes de documentos](../BackEnd/mtr/testes/test_documentos_homologacao.py).
