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

Autenticar **não** cria usuário pessoal, `OperadorMTR` ou `VinculoAmbientalSIGOR`, não promove evidências, não modifica permissões do operador e não concede emissão, PDF, leitura ou recebimento. A conexão não substitui o mapeamento privado de conta utilizado pelos executores atuais. Seu reaproveitamento automático por esses executores é uma integração separada: deve conferir empresa, unidade, operador e escopo de cada operação, preservando os gates existentes. Nenhum executor foi alterado para consumir novas credenciais implicitamente.

A conferência comercial da nova tela é somente leitura. Os dados atuais de pedido/frete exibidos ali não substituem o snapshot ambiental. O formulário e a revisão continuam usando os serviços e confirmações existentes. Catálogos fictícios são oferecidos apenas no contexto de dados simulados; não são apresentados como classificação ambiental verificada.

## Documento e diagnóstico de autenticação

O manual oficial do endpoint gettoken orienta preencher cpfCnpj com o CPF do usuário SIGOR, e unidade com o código do empreendimento vinculado. O CNPJ informado no portal identifica o empreendimento e não comprova que ele é o documento aceito para autenticar a pessoa pela API. A interface aceita CPF ou CNPJ sem alterar silenciosamente o documento; não cadastra usuário ZenWaste adicional.

A base permanece fixa em homologação. Erros seguros retornam categoria, status HTTP e código numérico da API quando disponível, sem resposta original, token, senha ou documento. Os logs incluem somente categoria e códigos; nunca stack trace ou causa externa. A interface distingue recusa de acesso, rede, TLS e resposta incompatível. Uma mensagem genérica anterior não permite concluir se a falha foi de senha, rede ou contrato; repetir uma tentativa pelo usuário após o deploy gera o diagnóstico necessário.
