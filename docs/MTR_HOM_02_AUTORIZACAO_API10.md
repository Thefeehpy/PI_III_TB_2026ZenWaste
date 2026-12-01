
# MTR-HOM-02 — Autorização segregada da API10 HML

O fluxo restrito usa uma intenção independente, preparada e previamente revisada. A decisão é exclusiva de **HOMOLOGAÇÃO — ENSAIO**, com origem e aptidão simuladas e sem alegação de licença ambiental. IDs, referência, hashes, empresa, CNPJ, unidade, conta, operador e executor são dados verificados da intenção e do runtime privado.

## Arquitetura e controles

- O operador individual do snapshot solicita. O concedente é uma pessoa distinta com conta individual ativa e delegação explícita no grupo Django `MTR_API10_CONCEDENTES_HML`. A confirmação administrativa é pessoal. A administração responsável deve verificar a identidade civil e a distinção entre pessoas antes de vincular o grupo. A aplicação rejeita o mesmo ID ou nome individual e não provisiona o grupo ou seus membros.
- O comando local registra habilitação para `SOLICITAR` e `CONCEDER`. Uma evidência posterior, distinta das evidências de habilitação e de concessão, é necessária para registrar `DESPACHAR`. O comando carrega só metadados privados e calcula o SHA-256 da evidência conferida. O arquivo não confere poder por si só.
- A trilha usa eventos imutáveis do despacho independente, protegidos pelo gatilho PostgreSQL que já existe. Cada decisão tem o escopo assinado, identidade autenticada, ações e hash da evidência. A chave API10 usa um domínio de assinatura próprio para a habilitação, separado do domínio da concessão e de Q2. Os detalhes privados desses eventos são omitidos do DTO. Revogar acrescenta um fato, e não edita os registros anteriores. O bloqueio da empresa serializa a criação das decisões e a vinculação de solicitação e concessão. Uma evidência divergente para a mesma etapa é recusada.
- A concessão usa os modelos existentes e exige o mesmo concedente designado, com vigência contida na habilitação. A liberação de envio deve caber na janela da concessão. A rede depende da decisão de envio, da concessão, do manifesto privado de liberação e da flag de rede HML. O fluxo restrito não consulta nem promove os campos globais do operador como autoridade de emissão.
- Um recibo de idempotência só é reapresentado após as conferências do escopo e da vigência. A tentativa é consumida no PostgreSQL antes do transporte. A camada de rede restringe o envio ao contexto da tentativa ativa. O bloqueio consultivo de sessão serializa a revogação com o transporte, sem manter transação SQL aberta enquanto ocorre HTTP. A revogação é efetiva quando seu evento é gravado. Uma chamada já iniciada pode terminar. O banco do runtime deve usar sessão PostgreSQL direta para esse bloqueio.
- Resultado incerto preserva a mesma intenção, referência e tentativa consumida. A consulta API20 fica sujeita à autorização consultiva separada. A autoridade de emissão desta tarefa não habilita consulta, baixa, PDF ou outros fluxos.
- A projeção identifica o ensaio na listagem e no detalhe. O número retornado, quando houver, aparece com o rótulo de homologação. Os bytes do corpo SIGOR permanecem regidos pelos contratos existentes. As projeções legadas de frete não recebem nova autoridade, operações ou rótulos.

Nenhuma migration adicional é necessária. A habilitação não possui renovação implícita. Se houver expiração, revogação ou divergência depois de uma decisão gravada, interrompa o procedimento e delibere sobre a intenção existente. Uma nova referência para contornar a tentativa consumida permanece fora do procedimento.

## Diagnóstico local

Use somente o runtime PostgreSQL isolado verificado. Mantenha a rede de escrita fechada na inspeção. O comando consulta identidade e estrutura e não abre o arquivo de credenciais nem autentica no SIGOR. Ele indica as fontes detectadas e fornece o SHA-256 do escopo compatível para a conferência posterior.

```text
python manage.py mtr_habilitar_api10 diagnosticar --empresa <id> --intencao <uuid>
```

- `MTR_SIGOR_CONFIGURACAO_ARQUIVO` carrega o mapa estático e o executor. `MTR_SIGOR_CADASTRO_API10` fornece metadados privados de representação, decisão ambiental, conta e unidade. No fluxo restrito, a estrutura do cadastro é vinculada à revisão. Um mapa estático conflitante ou executor divergente fecha o fluxo.
- `MTR_SIGOR_CREDENCIAIS_ARQUIVO` precede as variáveis `<REF>_CPF_CNPJ`, `<REF>_SENHA` e `<REF>_UNIDADE`. Se configurado, o arquivo inválido causa falha. A unidade da credencial só é conferida pelo transporte depois da tentativa autorizada. O diagnóstico de estrutura é insuficiente para confirmar autenticação ou habilitação ativa no SIGOR.
- `MTR_SIGOR_API10_CHAVE_B64` é a chave privada de servidor, e nunca deve entrar em evidências, terminal compartilhado ou versionamento. O diagnóstico informa apenas presença.

## Procedimento após autorização humana específica

1. Conferir o vínculo SIGOR HML e os papéis atuais. Registrar separadamente a decisão de ensaio e a delegação para API10. A evidência administrativa deve indicar empresa, CNPJ, conta, unidade, operador do snapshot, concedente, executor, ID, referência, ambos os hashes, ações, janela com fuso e limite de uma tentativa.
2. Reexecutar o diagnóstico no runtime isolado. Em terminal próprio, o concedente designado executa `mtr_habilitar_api10 habilitar` com empresa, intenção, seu login, arquivo de evidência relativo ao cadastro privado, SHA-256 do escopo conferido, início e fim em ISO 8601 com fuso. A autenticação e a frase de confirmação vinculam o concedente à decisão.
3. O operador do snapshot utiliza a sessão empresarial e a própria sessão individual para solicitar pela jornada MTR. O concedente, em terminal, usa `mtr_conceder_api10 --solicitacao <uuid> --concedente <login> --evidencia-aprovacao <sha256> --minutos <1-a-60>`. A concessão tem prazo próprio e continua sujeita à liberação separada do envio.
4. Somente se houver decisão humana específica para transmitir, usar `mtr_habilitar_api10 liberar-envio` com o escopo já conferido, evidência própria de envio e janela válida na concessão. Depois, configurar o manifesto privado da intenção e a rede HML no executor autorizado. A revogação usa `mtr_habilitar_api10 revogar`, com empresa, intenção, concedente autorizado e arquivo de evidência. A autorização operacional não deve ser presumida a partir deste procedimento.

Os comandos de gravação ficaram restritos aos testes com dados fictícios. A conta, a chave, o grupo e as decisões operacionais exigem autorização específica.
