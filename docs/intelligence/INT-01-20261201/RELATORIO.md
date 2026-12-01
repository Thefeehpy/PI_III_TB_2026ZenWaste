# INT-01 — Motor puro ZenWaste Intelligence

Agente: `codex-greis-win01`. Base: `019f25ea886fdfca26a744026185f9bca6b023b8`.
Implementação aprovada pelo operador em 01/12/2026, restrita ao domínio puro.
Branch: `feature/intelligence-motor-dominio-greis-20261201`.

## Entrega e arquitetura

O pacote `BackEnd/mercado/intelligence` calcula indicadores a partir de fatos
fornecidos pelo chamador. Não importa Django, configurações, ORM, SDK de IA ou
provedores HTTP. Não determina se um pagamento é real nem autoriza acesso empresarial.
Essas decisões pertencem aos futuros adaptadores e à política da INT-03.

- `dto.py`: dataclasses imutáveis de entrada, métricas, janelas e resultado.
- `normalizacao.py`: validação matemática, normalização e apresentação decimal.
- `motor.py`: deduplicação, agrupamento, janelas, estatísticas e histórico.
- `test_intelligence.py` e `testdata/intelligence_v1_golden.json`: fixtures sintéticas
  e resultados esperados calculados independentemente da execução.

Funções puras e DTOs atendem ao escopo sem criar hierarquia de Strategy/Adapter
antes de existirem provedores. O relógio é um argumento obrigatório. Nenhuma
dependência foi adicionada. O app label `market` e os contratos legados permanecem
inalterados; não há novas rotas REST, models ou migrations.

## Metodologia `zw-intelligence-v1`

### Contrato de entrada e comparabilidade

`Operacao(id, grupo, instante, preco_unitario, quantidade)` recebe preço e quantidade
como `Decimal` ou texto decimal. Floats, bools, zero, negativos e valores não finitos
são rejeitados. Limites do contrato puro: valor menor que `1e18`, até 12 casas
decimais e texto numérico com até 64 caracteres; os limites são conferidos antes
e depois da conversão. Entradas não são truncadas para fazê-las caber.

`Grupo(contexto, material, moeda, unidade, qualidade=None, regiao=None)` identifica
um recorte. `contexto` é uma chave opaca fornecida pelo adaptador e deve distinguir
empresa, perspectiva e origem. Não é um mecanismo de autenticação ou anonimização.
Uma operação tem um único material/recorte; futuros adaptadores devem fornecer IDs
coerentes com esse contrato. Não há benchmark ou escolha de fatos financeiros aqui.

Textos têm no máximo 160 caracteres e são aparados. Moeda usa código de três letras
maiúsculas, sem consulta de catálogo cambial nem conversão implícita de moeda.
Material, região e qualidade preservam a identificação declarada; não são derivados
de texto livre. Moedas, materiais, contextos e dimensões distintas não se misturam.

Unidades aceitas: `kg`, `t`, `m3`, `un`, `l`, `folha`, `oz_t`, `dmtu`.
Somente `t` é convertida para `kg`: quantidade × 1000 e preço unitário ÷ 1000.
Não há equivalência entre peças, volume, massa, onça troy e dmtu. Unidades não
suportadas são rejeitadas. O chamador precisa confirmar a especificação do material;
um código genérico de sucata não vira automaticamente uma liga específica.

Ausências permanecem `None`. Se o recorte depender de região/qualidade, o chamador
deve declará-las em `dimensoes_exigidas`; ausências produzem `nao_comparavel`,
contagens conhecidas e métricas/variação nulas. Sem essa exigência, o resultado é
somente o agrupamento declarado, sem afirmar cobertura regional ou de qualidade.

### Tempo, deduplicação e histórico

O instante de referência e cada fato exigem timezone. O corte é o início do dia
local em `America/Sao_Paulo`: atual `[D-30, D)`, anterior `[D-60, D-30)` e histórico
`[D-90, D)`. Comparações de instantes são feitas em UTC. Meias-noites historicamente
inexistentes por horário de verão são normalizadas ao primeiro instante válido.
Não entram fatos de hoje/futuro ou anteriores ao histórico; sua contagem é retornada.

Deduplicação por `(contexto, id)`, antes do corte temporal. Cópias canonicamente
iguais contam uma vez. Versões divergentes são rejeitadas em conjunto, inclusive
quando uma cópia é matematicamente inválida; não se escolhe uma versão arbitrária.
O resultado contém motivos seguros e contagens. Isso não substitui a deduplicação
de JOINs de pagamentos a ser comprovada na INT-03.

O histórico possui 90 posições diárias por grupo, sem interpolação. Dias sem fatos
têm contagem zero e preço/mediana/volume nulos; não são 90 observações artificiais.
`grupos` permite informar recortes esperados sem fatos, exibidos como indisponíveis.

### Estatísticas, tendência e atípicos

- Média aritmética dos preços unitários por operação; não ponderada por quantidade.
- Mediana ordenada, usando a média dos dois centrais quando necessário.
- Volume: soma das quantidades canônicas; operações: contagem após deduplicação.
- Variação: `(média_atual / média_anterior - 1) × 100`, somente com no mínimo dez
  operações em cada janela do mesmo grupo.
- Acima de +2%: `alta`; abaixo de -2%: `queda`; bordas inclusivas: `estavel`.
  A classificação compara somas e contagens por multiplicação cruzada, sem usar
  valores arredondados de apresentação.
- Menos de dez em alguma janela: `insuficiente`, métricas conhecidas preservadas,
  tendência `indeterminada` e variação nula. Ambas vazias: `indisponivel`.
- Atípicos por janela/grupo com no mínimo dez fatos: quartis inclusivos, posição
  `(n-1)×p`, interpolação linear e cercas `Q1 - 1,5×IQR`, `Q3 + 1,5×IQR`.
  Observações fora das cercas são sinalizadas por ID e permanecem nos cálculos.

A precisão interna é 64 dígitos, contexto local e `ROUND_HALF_EVEN`; o contexto
decimal ambiente não é alterado nem determina os resultados. Divisões não terminantes
são representadas nessa precisão explícita. `Resultado.para_dict()` preserva decimais
como strings, sem float. `arredondar_exibicao()` usa `ROUND_HALF_UP` e duas casas por
padrão; essa apresentação nunca alimenta a tendência.

## Uso mínimo — somente fixture

```python
from datetime import datetime
from mercado.intelligence import Grupo, Operacao, analisar

grupo = Grupo('fixture:empresa-a:compras', 'PEAD', 'BRL', 'kg')
fato = Operacao('fixture-1', grupo,
                datetime.fromisoformat('2026-11-20T12:00:00-03:00'), '2.80', '500')
resultado = analisar([fato], referencia=datetime.fromisoformat('2026-12-01T12:00:00-03:00'))
assert resultado.indicadores[0].situacao_dados == 'insuficiente'
```

## Limites e próximos blocos

Os dados desta entrega são sintéticos. O motor não fornece preços atuais de mercado
nem comprova proveniência comercial real. Políticas de acesso entre empresas e de
conclusão da negociação aguardam decisão antes da INT-03. INT-02 exige autorização
própria para persistência/importações; INT-04 para interpretação; interface fica na
INT-05. Não houve acesso ao banco principal, `.env` ou APIs, nem uso real de Gemini.
Os módulos comerciais/MTR não foram alterados por esta implementação.

Fontes de planejamento: [handoff INT-00](https://github.com/MatheusSantosAmaral/zenwaste-context/blob/main/handoffs/2026-11/INT-00-20261128-codex-intelligence.md)
e [metodologia proposta](https://github.com/MatheusSantosAmaral/zenwaste-context/blob/dbdeeebdd0f04d2955f0f32bf14e3cfce358e0d5/documentos/matheus_amaral/03_MODELO_CONTRATOS_METODOLOGIA.md).
Resultados executados em [EVIDENCIAS.md](EVIDENCIAS.md). Handoff será publicado
na `main` do Super Brain pelos scripts oficiais, sem merge automático do produto.
