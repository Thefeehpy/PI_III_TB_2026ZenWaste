# INT-02 — Persistência e importação controlada de referências

Agente: `codex-greis-win01`. Base: `019f25ea886fdfca26a744026185f9bca6b023b8`, `backend-pg`.
Branch: `feature/intelligence-fontes-persistencia-greis-20261201`.
Claim: `INT-02-20261201`, publicada no Super Brain em `84844a95f9967ff6b02eb24ee14c59be02d6bec6`.
Esta entrega é independente do motor puro da [INT-01 / PR 36](https://github.com/Thefeehpy/PI_III_TB_2026ZenWaste/pull/36), ainda em rascunho na verificação. Não incorpora código pendente desse PR.

## Resultado

Três modelos novos no app `mercado`, preservando o label `market`, seus endpoints e as sugestões de anúncios:

| Modelo | Responsabilidade |
|---|---|
| `SerieReferenciaMercado` | Fonte, série, versão da definição, especificação, unidade/moeda originais, atribuição, termos e autorização de publicação |
| `ExecucaoImportacaoMercado` | URL oficial, parâmetros, coleta, SHA-256, versão do parser, estado, contagens e eventos de tentativas com códigos sanitizados |
| `ObservacaoReferenciaMercado` | Valor `Decimal(38,18)` ou lacuna, período econômico semiaberto, publicação conhecida, execução de origem e cadeia de revisões |

A precisão foi ampliada em relação ao `Decimal(24,8)` proposto na INT-00 para evitar arredondamento prematuro. A migration inicial não depende de tabelas comerciais e cria somente as três tabelas `market_*`, índices, constraints e funções/triggers próprias. Nenhum histórico demonstrativo legado é promovido a fonte oficial.

Definições e observações são imutáveis também por SQL. Execuções publicadas preservam seus dados; somente novos eventos de auditoria podem ser acrescentados, mantendo o prefixo histórico intacto. A cadeia de revisão valida série, período, sequência e execução anterior publicada; o vínculo anterior é único. Os triggers não substituem controle de acesso do banco e não impedem um administrador de desativá-los.

## Importação e leitura

Os comandos Django são `importar_pink_sheet` e `importar_ptax --inicio AAAA-MM-DD --fim AAAA-MM-DD`. São operações administrativas separadas das consultas; não há novo endpoint nem execução por GET. Não aceitam URLs arbitrárias, arquivos locais ou versão de parser fornecida pelo cliente.

O transporte usa HTTPS com certificados/hostname padrão, sem credenciais, proxies de ambiente ou redirects. Limite de 8 MiB, timeout de socket de 15 segundos e orçamento de 45 segundos conferido entre blocos. Não há retry automático; uma nova execução controlada registra outra tentativa. O XLSX tem limites de expansão ZIP (64 MiB totais/16 MiB por membro), quantidade de arquivos e razão de compressão; entidades, fórmulas, macros e vínculos externos são recusados.

Download e parse ocorrem fora da transação de publicação. Um advisory lock transacional PostgreSQL por fonte serializa reservas/publicações; a constraint fonte + hash + parser resolve a idempotência. A transação publica o lote inteiro ou nenhum ponto. Falhas ficam na execução de auditoria, fora do rollback dos pontos. Uma tentativa tardia falha pode ser registrada sem invalidar um lote já publicado por outra tentativa. Execuções interrompidas podem ser retomadas com o mesmo artefato/parser, preservando eventos anteriores. Lotes coletados antes de outro já publicado são recusados.

Cada novo artefato válido cria uma edição rastreável dos pontos, inclusive quando um ponto manteve seu valor. Correção para ausência é revisão com `null`, sem reutilizar o preço anterior. Mesma fonte/hash/parser reutiliza a execução. Mudanças no registro de definições precisam de versão nova; ao reprocessar o mesmo artefato, também é necessário incrementar a versão do parser.

### Pink Sheet

Lê `Monthly Prices` pelo nome; valida título, cabeçalhos, unidades e a descrição/atribuição de Aluminum e Copper. São referências de metais primários em `USD/mt`, sem equivalência com preço de resíduo brasileiro. Minério em `USD/dmtu` não foi habilitado. Marcadores conhecidos e meses omitidos dentro do histórico tornam-se lacunas. Arquivo que perde períodos do histórico já aceito é recusado como truncado. Um lote inteiramente ausente não substitui o último válido.

O comparador usa o último mês com valor efetivamente publicado e o mês calendário imediatamente anterior. Não pula uma lacuna, não interpola dias nem usa janela móvel diária. `publicado_em` no Pink registra a data da edição declarada por `Updated on`; não representa a primeira divulgação original de cada mês histórico.

Os [termos de datasets do Banco Mundial](https://www.worldbank.org/ext/en/legal/terms-conditions/datasets) preveem CC BY 4.0 como padrão, com exceções e atribuição de terceiros. As duas séries inspecionadas citam Bloomberg, Engineering and Mining Journal, Platts Metals Week, Thomson Reuters Datastream e World Bank. **Ambas permanecem com `publicacao_habilitada=False`**: importar/validar não certifica permissão de redistribuição das séries de terceiros. A liberação exige revisão específica e nova definição versionada. `observacoes_publicaveis` aplica essa restrição.

### PTAX

O contrato usado é `CotacaoMoedaPeriodo` para USD: `tipoBoletim=Fechamento`, `cotacaoVenda`, `paridadeVenda=1`. Abertura/intermediários são descartados; boletim desconhecido, duplicata de fechamento, paginação e dado inválido recusam o lote. Intervalo inclusivo máximo de 31 dias. Cada data sem fechamento permanece `null`, inclusive feriados e fins de semana, sem presumir o motivo. O timestamp textual original é preservado, sem inventar timezone/data de primeira publicação.

Atribuição ao Banco Central e ODbL constam da definição, conforme o [catálogo oficial](https://dadosabertos.bcb.gov.br/dataset/dolar-americano-usd-todos-os-boletins-diarios). O endpoint de consulta diária simplificado não foi usado porque a resposta verificada não traz `tipoBoletim`; o endpoint de todos os boletins permite selecionar o fechamento explicitamente.

`conversao_mensal_indicativa` mantém valor/unidade originais e só calcula `BRL/mt` pela média Decimal dos fechamentos do mesmo mês quando as datas recebidas correspondem exatamente a um `CalendarioValidado`. Esse objeto é um atestado operacional externo: mês, datas esperadas, referência oficial e hash da evidência revisada. **A INT-02 não coleta nem homologa calendário real automaticamente**; nenhuma conversão real é habilitada por padrão. Sem atestado/cobertura, retorna USD e motivo explícito. Não usa o câmbio de hoje nem infere feriados de segunda a sexta. Não converte para kg ou compara com resíduos.

## Validação e limites

Resultados reproduzíveis, identidade do cluster e matriz T11/T12/T13/T14/T22: [EVIDENCIAS.md](EVIDENCIAS.md).

`openpyxl==3.1.5` é a única dependência direta adicionada. `requirements.txt` foi convertido de UTF-16 para UTF-8; comparação das linhas decodificadas confirmou todos os demais pins intactos. A instalação local foi isolada com `pip --target`, sem modificar o ambiente anterior.

A migration foi aplicada em PostgreSQL 17.12 novo, vazio e identificado antes de configurar a conexão Django. Reversibilidade foi exercitada somente sem dados. Reverter essa migration em histórico populado elimina as tabelas e exige decisão separada; o rollback operacional desta entrega é interromper importadores preservando a auditoria.

Não há scheduler, arquivo bruto arquivado para replay offline, calendário homologado, interface, cache/análise IA, benchmark ou integração do motor INT-01. A referência do artefato é URL + hash; a fonte pode alterar/remover o recurso. Licenças de terceiros, operação contínua e retenção de artefatos exigem revisão posterior. Merge, deploy e aplicação no banco principal continuam fora desta entrega.
