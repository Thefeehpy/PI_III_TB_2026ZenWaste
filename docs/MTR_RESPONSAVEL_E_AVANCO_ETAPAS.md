# MTR: responsável declarado e avanço de etapas

Implementação local de 29/11/2026, aprovada na conversa do projeto.

## Comportamento

A conta empresarial continua sendo o acesso ao sistema. Na revisão do MTR, a
empresa informa **nome e RE/matrícula do responsável**, sem criar uma conta
pessoal ou fornecer uma segunda senha. A matrícula é texto e preserva zeros
iniciais. Essa informação é uma declaração da empresa autenticada.

Ao usar **Validar e continuar** na segunda etapa:

1. Alterações visíveis são salvas com a versão atual e chave de idempotência.
2. O servidor valida os dados salvos.
3. Quando não existem pendências, a tela avança para **Revisar e autorizar** e
   coloca o foco na etapa atual.
4. Pendências ou falha de rede mantêm a etapa e os campos para correção.
5. Um salvamento de resultado incerto bloqueia novos comandos até a consulta do
   recibo original, sem validar uma edição antiga como se fosse a atual.

A aprovação da revisão avança para **Emissão e documento**. O nome e a matrícula
ficam no snapshot aprovado e no histórico. O recebimento ambiental também usa
nome e matrícula. Credenciais e autorização da integração governamental seguem
separadas no servidor.

## Backend

- Migration `mtr/0007_responsavel_declarado_empresa`: permite operador sem usuário
  Django, adiciona nome declarado e matrícula, exige uma identificação coerente
  e impede registros duplicados da mesma declaração na mesma empresa.
- `POST /api/mtr/responsaveis/` recebe somente `nome` e `matricula`, usando a
  empresa da sessão. Não aceita senha, empresa ou habilitação enviados no corpo.
- Declarações iguais reutilizam o registro; uma declaração diferente preserva
  as anteriores. Não se cria usuário Django e não se concede habilitação SIGOR.
- O token de declaração fica em memória na interface, vale quinze minutos e
  exige a sessão empresarial em todos os comandos. É vinculado à empresa e ao
  responsável declarado; não é prova de autenticação pessoal.
- Revisões guardam nome, matrícula, empresa de origem, tipo de identificação e
  versão, além da data/hora dos registros existentes. Eventos incluem a
  identificação declarada. Comandos mantêm controle de versão e idempotência.
- O recebimento ambiental preserva a autoria nas repetições da mesma tentativa.
- Operadores individuais e revisões anteriores continuam compatíveis. O endpoint
  antigo é mantido para compatibilidade, sem formulário de senha na interface.

Backup anterior à migration local:
`.workspace/backend-local/backups/antes-responsavel-mtr-20261129-123901.dump`.
A migration foi aplicada no banco local, com `check` sem problemas e
`makemigrations --check --dry-run` sem mudanças pendentes.

## Verificação

As evidências desta etapa ficam em `test-results/mtr-responsavel-*`, incluindo
testes de interface, backend, compatibilidade, compilação, análise estática e
teste de navegador em banco descartável. Os testes usam identidades fictícias
e não executam emissão perante a CETESB.

- 150 testes de backend aprovados: responsável declarado, revisão, simulação,
  idempotência, permissões, isolamento empresarial, expiração e revogação,
  diagnóstico, integração, recuperação de tentativas e documentos.
- 43 testes de frontend aprovados, incluindo transições de etapas, salvamento
  antes da validação, pendências, falha de rede e preenchimento por nome/RE.
- TypeScript e ESLint aprovados nos arquivos alterados.
- Compilação de produção (`npm run build`) aprovada. A primeira execução junto
  ao teste de navegador excedeu o tempo de preparação; a compilação separada
  concluiu com sucesso. O teste de navegador aprovado usou Vite em desenvolvimento.
- Teste completo no Chromium aprovado: pendências mantêm a etapa, os dados
  editados são salvos antes da validação, revisão registra nome e matrícula,
  aprovação avança e a emissão é simulada. O PostgreSQL confirmou ausência de
  alterações comerciais e de baixas de estoque. Evidências em
  `test-results/test_zenwaste_fretes_e2e_4c74abf52d1c/`.

As alterações não foram publicadas no GitHub. `.workspace`, backups e
credenciais locais continuam fora do Git.
