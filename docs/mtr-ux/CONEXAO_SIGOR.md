# Conexão SIGOR pela interface

Acesso em **MTR Inteligente → Conexão SIGOR**, sem abas de dados empresariais. A empresa é obtida da sessão autenticada. Para conectar, informe o documento do usuário SIGOR, senha SIGOR e unidade diretamente. Não há cadastro nem login adicional de operador pessoal nesta tela. A sessão empresarial continua obrigatória.

## Contrato

- `GET /api/mtr/sigor/conexao/`: disponibilidade e conexões diretas da empresa da sessão. Não exige token pessoal de operador.
- `POST /api/mtr/sigor/conexao/`: recebe `cnpj` (14 dígitos), `senha` (preservada literalmente) e `unidade` (inteiro positivo). Exige sessão empresarial ativa e HTTPS fora do desenvolvimento. Retorna identificador, unidade, estado e data da última autenticação, nunca senha, documento ou token SIGOR.
- `POST /api/mtr/sigor/conexao/{id}/revogar/`: remove a credencial cifrada da conexão direta da própria empresa. Repetição é segura.

Autenticação usa apenas o cliente HML existente e sua rota fixa de token. Não há URL informada pelo usuário, proxy, redirecionamento, retry automático, fallback de método, consulta de catálogo ou emissão nessa ação. O token SIGOR é descartado ao finalizar a verificação. A data significa **último acesso verificado**, não sessão permanente nem comprovação de perfil ambiental.

O campo legado `cpf` (11 dígitos) permanece aceito para compatibilidade; envie somente um documento. O transporte envia o identificador no campo `cpfCnpj` da API SIGOR.

## Configuração externa

A migration `mtr/0010_conexaosigor` cria o armazenamento privado. A `mtr/0011_conexao_sigor_empresa` permite conexão sem operador e garante uma conexão direta por empresa/unidade. Registros individuais anteriores são preservados, sem recifrar ou reutilizar suas credenciais automaticamente; não aparecem na listagem direta. Aplicação em ambiente hospedado/compartilhado segue o procedimento autorizado desse ambiente.

- `MTR_SIGOR_CONEXAO_CHAVE`: chave Fernet gerada e guardada fora do repositório e do banco, no gerenciador de segredos do servidor. Nunca usar `SECRET_KEY` como substituta. Preservar a chave em recuperação; sua perda torna as credenciais antigas ilegíveis. Rotação exige recifrar as conexões antes de remover a chave anterior.
- `MTR_SIGOR_CONEXAO_HML_HABILITADA=true`: disponibiliza a funcionalidade quando a chave é válida.
- `MTR_SIGOR_CONEXAO_REDE_AUTORIZADA=true`: autoriza exclusivamente a autenticação HML por este fluxo. Mantida desligada nesta implementação/testes. Habilitar somente após autorização do responsável pelo ambiente.
- Instalar as dependências do backend, incluindo `cryptography`. Servir por HTTPS, manter DEBUG desligado em hospedagem e configurar o proxy seguro conforme a infraestrutura real, sem confiar em headers arbitrários.

Sem configuração válida, a tela indica a pendência e bloqueia o envio. Nos testes, `MTR_SIGOR_CONEXAO_TRANSPORTE` aceita somente um transporte explicitamente falso (`rede_real=False`).

## Limites e garantias

As credenciais são cifradas com autenticação e vinculadas, dentro do conteúdo cifrado, à empresa e à unidade, com `operador=null` no novo fluxo. O banco mantém uma conexão direta por esse escopo. Não retornar nem registrar os valores sensíveis; manter logs de corpo de requisição desligados também no proxy/APM. Respostas usam `Cache-Control: no-store`. O frontend usa a sessão empresarial existente e limpa a senha SIGOR após sucesso ou falha, sem persistir documento, senha ou token SIGOR no navegador.

Autenticar **não** cria usuário pessoal, `OperadorMTR` ou `VinculoAmbientalSIGOR`, não promove evidências, não modifica permissões do operador e não concede emissão, PDF, leitura ou recebimento. O executor legado continua usando seu mapeamento privado. O fluxo explícito de envio pela interface, descrito abaixo, resolve a conexão da geradora somente depois da revisão e confirmação de cada manifesto.

A conferência comercial da nova tela é somente leitura. Os dados atuais de pedido/frete exibidos ali não substituem o snapshot ambiental. O formulário e a revisão continuam usando os serviços e confirmações existentes. Catálogos fictícios são oferecidos apenas no contexto de dados simulados; não são apresentados como classificação ambiental verificada.

## Documento e diagnóstico de autenticação

O manual oficial do endpoint gettoken orienta preencher cpfCnpj com o CPF do usuário SIGOR, e unidade com o código do empreendimento vinculado. O CNPJ informado no portal identifica o empreendimento e não comprova que ele é o documento aceito para autenticar a pessoa pela API. A interface aceita CPF ou CNPJ sem alterar silenciosamente o documento; não cadastra usuário ZenWaste adicional.

A base permanece fixa em homologação. Erros seguros retornam categoria, status HTTP e código numérico da API quando disponível, sem resposta original, token, senha ou documento. Os logs incluem somente categoria e códigos; nunca stack trace ou causa externa. A interface distingue recusa de acesso, rede, TLS e resposta incompatível. Uma mensagem genérica anterior não permite concluir se a falha foi de senha, rede ou contrato; repetir uma tentativa pelo usuário após o deploy gera o diagnóstico necessário.

## Envio pela interface na etapa Emitir e acessar

Na criação independente, `unidade_geradora` é opcional para compatibilidade. Quando informada, exige conexão direta ativa da própria empresa e preenche as unidades do cenário; isso não concede perfil ambiental. A lista mostra as unidades conectadas e exige escolha quando houver mais de uma. Sem unidade explícita, uma pendência mantém o bloqueio conservador da criação.

Tentativas `EM_DESPACHO`/`INDETERMINADA` bloqueiam outra criação, preparação e envio **da mesma unidade geradora**, conforme unidade do snapshot imutável e dos dados congelados. Uma unidade diferente pode seguir com suas próprias revisões e confirmações. Se a unidade da tentativa anterior estiver ausente, inválida ou divergente do snapshot, o bloqueio continua para todas. Os checks de preparação/envio continuam sob lock empresarial. Erro de bloqueio inclui `rascunho_id` e `unidade_pendente`, permitindo abrir a tentativa original pela interface. Nenhuma tentativa anterior é removida, reclassificada, liberada para reenvio ou conciliada com um MTR de outra unidade.

Na lista de manifestos, **Novo MTR para enviar ao SIGOR** inicia a preparação independente com `finalidade=ENVIO_SIGOR_HML`, sem copiar dados/revisões de simulações. A API também assume essa finalidade quando ela é omitida. O cadastro começa sem resíduo, códigos, evidências ou autorização de envio; o usuário deve preenchê-los e revisar. Não há criação de simulação local, escolha de natureza simulada nem ferramentas de preparação local na interface. As rotinas legadas de testes de backend precisam informar `SIMULACAO_LOCAL` explicitamente; não são acionadas pela jornada do produto.

Na etapa **Dados ambientais** de uma preparação independente editável, **Usar dados fictícios** preenche somente campos vazios com quantidade e códigos de exemplo identificados como fictícios. Preserva CNPJ, unidades, edição existente, fontes, comprovantes e `dados_simulados=false`; não salva nem envia automaticamente. Os identificadores de fixture continuam bloqueados pelo backend para revisão/envio HML. O aviso explica a substituição por códigos válidos e evidências antes de enviar. **Remover códigos fictícios** remove os identificadores de exemplo, preservando quantidade, participantes e códigos já substituídos pelo usuário. Não aparece em fretes, registros antigos de simulação ou preparações já aprovadas.

O salvamento normaliza tabulações/quebras de linha das descrições e da fonte para espaços. Preserva códigos, evidências e natureza da preparação. Outros controles, tipos inválidos, campos desconhecidos e limites de 200/300 caracteres continuam rejeitados. Erros de texto indicam o campo em `pendencias`; a tela substitui as pendências anteriores pelas da tentativa atual. Isso não verifica o conteúdo dos anexos nem comprova habilitação SIGOR.

A aba **A enviar** apresenta preparações para homologação. Registros simulados anteriores ficam no **Histórico**, somente para consulta, sem formulário de alteração nem ações de simulação. **Preparar MTR para homologação** inicia uma nova preparação independente; a referência, a revisão e a tentativa anteriores são preservadas. Não há conversão de uma tentativa simulada em governamental. Esse atalho não se aplica a manifestos de frete e não contorna tentativa inconclusiva. O componente de envio não consulta disponibilidade nem mostra checkbox/botão de envio bloqueado para registros locais antigos. Se a criação perder a resposta, recuperar o recibo abre a primeira etapa do registro retornado sem criar outro.

A entrada do MTR distingue **preparação** de **perfil ambiental autorizado**. A sessão empresarial pode abrir a preparação do primeiro manifesto mesmo sem vínculos ambientais, conforme `preparacao_geradora_disponivel` devolvido por `GET /api/mtr/sigor/perfis-ambientais/`. Esse campo não cria unidade, vínculo, operador ou autorização de envio. Os participantes e a unidade continuam sujeitos às validações da revisão e emissão. Quando há somente perfil Destinadora, essa área continua sendo a entrada padrão e o botão **Preparar MTR** abre a preparação sem conceder perfil Geradora. Falha de consulta não libera acesso por fallback. Após verificar o acesso SIGOR, **Continuar no MTR** retorna ao manifesto; na entrada, também atualiza os perfis.

O bloco **Enviar ao SIGOR de homologação** aparece na quarta etapa e consulta as pendências antes de habilitar ações. `MTR_SIGOR_ENVIO_INTERFACE_HML_HABILITADO=true` habilita exclusivamente este fluxo; também exige a configuração de conexão existente. Ausência da opção mantém o envio bloqueado. Nenhuma mudança ativa produção ou altera os gates do executor legado.

- `GET /api/mtr/sigor/rascunhos/{id}/envio-hml/`: disponibilidade, pendências, versão, resumo da revisão/payload e identificação da conexão, nunca credenciais. Exige sessão da empresa dona do rascunho.
- `POST .../envio-hml/preparar/`: exige responsável com capacidade `pode_autorizar`, versão e resumo da revisão atual, confirmação de preparo e `Idempotency-Key`. Persiste referência única e intenção não simulada. Não transmite ao governo.
- `POST .../envio-hml/enviar/`: exige HTTPS, responsável autorizado, confirmação explícita, mesma versão/revisão/payload, intenção e conexão conferidas. Persiste tentativa, consentimento e recibo em transação durável; autenticação e POST `/salvarManifestoLote` acontecem fora da transação. Revalida empresa, responsável, unidade, cifra, vínculos e integridade antes do único POST. Revogação/reconexão exige nova conferência. Mesma chave retorna recibo sem retransmitir; outra chave não contorna a tentativa consumida.
- `POST .../envio-hml/consultar/`: após tentativa inconclusiva, consulta a referência pela API20 sem repetir API10. Uma correspondência comprovada confirma o número; ausência ou erro mantém o estado indeterminado. A consulta não habilita novo envio.

O responsável pode ser identificado por nome e matrícula na sessão empresarial, conforme contrato de declaração já existente. A conta pessoal do fluxo assistido continua disponível; nenhuma permissão ambiental é concedida ao autenticar. Participantes, evidências, classificações e contexto continuam sujeitos às validações do manifesto. Rascunhos/referências de simulação, fixtures locais e dados alterados após revisão são bloqueados; não há conversão silenciosa de uma simulação para envio governamental. No cenário independente, permanece a restrição já existente da mesma empresa/unidade nos três papéis; fretes mantêm a validação da transportadora e do pedido contratado/pago.

O aceite do comando (202) não equivale a emissão. Somente uma resposta API10 ou consulta API20 correlacionada, com validações e número válidos, marca confirmação SIGOR. Falhas após o claim permanecem inconclusivas e bloqueiam novas referências da mesma operação. PDF e recebimento são etapas independentes; este fluxo não os executa automaticamente.

Testes podem injetar `MTR_SIGOR_ENVIO_INTERFACE_TRANSPORTE` somente com subclasse explicitamente falsa (`rede_real=False`). O runtime normal tem URL/método fixos de HML, TLS verificado, limites de resposta, sem redirects, cookies, proxy ou retry automático. Nenhum teste de interface dispara emissão real.

## Indicador de conexão no painel

O cabeçalho do MTR exibe **SIGOR conectado** em verde quando a funcionalidade está disponível e existe uma conexão não revogada com data de verificação válida. Com manifesto aberto, considera somente a unidade geradora salva; unidade ausente fica pendente. Na fila geral, indica a existência de uma conexão cadastrada para a empresa da sessão. A última verificação aparece no cabeçalho.

O indicador consulta somente `GET /conexao/`, ao abrir, recuperar foco/visibilidade e a cada 60 segundos com a aba visível. Não repete login na CETESB, não consulta segredos e não comprova uma sessão governamental permanente nem autorização de emissão. Falha na consulta substitui o indicador verde por status indisponível, sem revogar a credencial. Empresa/unidade diferentes remontam o componente e respostas antigas são descartadas.

## SIGOR-SOMENTE-HOMOLOGACAO-01 — validação

Base `938558d`, mesma branch `feature/mtr-destinadora`. Sem deploy ou alteração no banco publicado. A mudança é da jornada e do padrão de criação, sem novas migrations nem remoção de registros históricos. O envio externo continua dependendo de dados válidos, revisão, responsável, conexão e confirmação; nenhuma chamada governamental foi executada nesta tarefa.

- Backend: 96 testes aprovados em PostgreSQL descartável, incluindo criação HML padrão, simulação explícita somente nas fixtures legadas, fila/histórico, idempotência, bloqueio de tentativa incerta, emissão conectada com transporte falso e regressão da destinadora.
- Frontend: suíte de 104 cenários e verificação dirigida de 48 cenários (incluindo o novo registro antigo somente leitura). As expectativas antigas do nome da aba/mensagem vazia foram atualizadas; repetição final dos nove testes da fila passou. Os demais cenários passaram, inclusive geradora, destinadora, transportadora e notificações.
- TypeScript `tsconfig.app.json --noEmit`, ESLint dos arquivos alterados, build Vite e `git diff --check` aprovados. Avisos preexistentes de Browserslist/tamanho do bundle permanecem.
- O simulador de backend continua necessário às verificações offline. Seu acesso explícito não está disponível pela página do produto e não representa uma emissão governamental. Referências simuladas não são promovidas nem reenviadas como se fossem oficiais.
