
# MTR-HOM-01E — Aprovação individual em homologação

A aprovação administrativa autoriza uma pessoa a revisar e preparar uma intenção no fluxo independente. Vincula empresa, unidade, usuário individual, rascunho, versão, hash do cenário, hashes das evidências, vigência e aprovador. A aprovação e a revogação são fatos separados e imutáveis. O escopo fixo contém revisão e preparo em modo `HOMOLOGACAO`.

## Provisionamento do aprovador

O backend usa o Django Admin em `/admin/`, usuários e grupos de `django.contrib.auth`. O admin de empresas do ZenWaste administra entidades e papéis comerciais. O MTR também possui sessão individual e uma declaração empresarial para fluxos legados. A designação 01E usa a permissão explícita `mtr.aprovar_operador_homologacao`, conferida no usuário ou em seus grupos. Staff e superusuário, por si sós, não dão essa autorização.

**Após autorização humana específica**, um administrador Django já autorizado no ambiente isolado pode criar ou selecionar uma conta pessoal distinta do operador e atribuir somente **Aprovar e revogar operador do piloto MTR**, diretamente ou por grupo dedicado. Staff e superusuário são desnecessários para executar o comando.

Sem administrador Django no isolamento, um mantenedor autorizado pode usar um shell Django com a configuração protegida do banco isolado, credencial de manutenção sob sua guarda e rede SIGOR fechada. O procedimento a seguir provisiona uma conta comum. Execute o bloco apenas após a autorização específica de provisionamento, em sessão de manutenção pessoal. Se a conta já existir, confira sua titularidade e atribua a permissão administrativamente.

```python
from getpass import getpass
import sys
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.contrib.auth.password_validation import validate_password
from django.db import transaction
from mtr.sigor.preparacao import exigir_ambiente_mtr05

if not sys.stdin.isatty():
    raise RuntimeError("Use um terminal pessoal.")
exigir_ambiente_mtr05()
User = get_user_model()
login = input("Login pessoal do aprovador autorizado: ").strip()
if not login or User.objects.filter(username=login).exists():
    raise RuntimeError("Forneça um novo login autorizado.")
pessoa = User(username=login, is_active=True, is_staff=False, is_superuser=False)
pessoa.full_clean(exclude=["password"])
senha = getpass("Senha inicial local: ")
if senha != getpass("Confirme a senha inicial local: "):
    raise RuntimeError("Senhas divergentes.")
validate_password(senha, user=pessoa)
if input(f"Digite PROVISIONAR {login}: ") != f"PROVISIONAR {login}":
    raise RuntimeError("Provisionamento cancelado.")
with transaction.atomic():
    exigir_ambiente_mtr05()
    permissao = Permission.objects.get(
        content_type__app_label="mtr", codename="aprovar_operador_homologacao",
    )
    pessoa.set_password(senha)
    pessoa.save()
    pessoa.user_permissions.add(permissao)
del senha
```

Salve o bloco como um arquivo Python privado e execute-o no shell Django do ambiente já verificado, com `manage.py shell -c`. Por exemplo, configure `MTR_HOM_PROVISIONAMENTO` com o caminho privado e use `python manage.py shell -c "import os, runpy; runpy.run_path(os.environ['MTR_HOM_PROVISIONAMENTO'])"`. Use uma conta que pertença ao aprovador autorizado e registre a decisão no meio privado. A remoção da permissão administrativa impede novas decisões por essa pessoa. Para interromper acessos já delegados, revogue as aprovações correspondentes.

## Operação posterior do piloto

1. Confira a representação, a correspondência cadastral e a aptidão da unidade nos três papéis. A comprovação do papel de gerador e a autoridade de quem designa o operador exigem conferência administrativa.
2. Arquive a evidência sanitizada de representação e participantes e a decisão ambiental aprovada sob a pasta privada do `cadastro-api10.json`. Registre os SHA-256 e as confirmações administrativas no cadastro privado. Os caminhos usados pelo comando são relativos àquela pasta. O comando verifica os bytes e registra somente hashes e identificadores.
3. Na jornada empresarial isolada, abra **Ferramentas de homologação e testes** e escolha **Novo MTR de homologação**. A opção chama `POST /api/mtr/rascunhos/` com `{"tipo":"HOMOLOGACAO_INDEPENDENTE"}`. Salve a versão exata aprovada. Preencha `contexto.evidencia_participantes` e `contexto.evidencia_classificacao` com os hashes do cadastro. Preserve a procedência declarada e os bloqueios para dados ou catálogos simulados. `GET /api/mtr/rascunhos/{id}/validacao/` exibe as pendências.
4. No runtime isolado, com `MTR_SIGOR_CADASTRO_API10` apontando para o cadastro privado, execute a prévia. Compare o conteúdo e a versão do rascunho com a decisão ambiental aprovada e confira o hash, os dois arquivos e a unidade.

```powershell
$escopo = @(
  '--empresa', '<id-da-empresa>', '--operador', '<usuario-individual>',
  '--rascunho', '<uuid-do-rascunho>',
  '--evidencia-representacao', 'evidencias/representacao-sanitizada.md',
  '--evidencia-ambiental', 'decisao-ambiental.json'
)
python manage.py mtr_aprovar_operador_homologacao conferir @escopo
```

Após autorização da decisão administrativa, use o mesmo escopo. Informe o início e o fim em ISO 8601 com fuso. Preserve a chave da decisão para repetir os mesmos argumentos. O aprovador autentica-se no terminal e digita a frase exibida.

```powershell
$chave = [guid]::NewGuid().ToString()
$decisao = @(
  '--aprovador', '<login-do-aprovador>', '--versao', '<versao-conferida>',
  '--cenario-sha256', '<sha256-da-previa>', '--chave', $chave,
  '--inicio', '<data-e-hora-com-fuso>', '--fim', '<data-e-hora-com-fuso>'
)
python manage.py mtr_aprovar_operador_homologacao aprovar @escopo @decisao
python manage.py mtr_preparar_homologacao --email '<email-local-da-empresa>' --usuario '<usuario-individual>' --rascunho '<uuid-do-rascunho>'
python manage.py mtr_aprovar_operador_homologacao revogar --empresa '<id-da-empresa>' --operador '<usuario-individual>' --aprovador '<login-do-aprovador>' --aprovacao '<uuid-da-aprovacao>'
```

No piloto local 01E, o launcher privado `verificar-01e.ps1` aceita os mesmos argumentos com `-Modo manage -Argumentos @('nome_do_comando', ...)`. Ele valida o alvo sem ler o dotenv do banco principal. Execute os comandos interativos em terminal pessoal.

O diagnóstico distingue a aprovação para preparo dos poderes globais e do vínculo de conta para a API10. Alterações no rascunho incrementam a versão e exigem nova aprovação, mesmo após reposição dos valores originais. A revisão mantém o escopo original. Após expiração ou revogação, o mesmo operador pode receber nova decisão para o mesmo rascunho já revisado, com nova chave e nova vigência. Vale a janela `início <= agora < fim`, inclusive para sessões abertas e reenvios de comandos já gravados.

## Limite da aprovação

Os campos globais `pode_revisar`, `pode_autorizar` e `verificado_homologacao` continuam dedicados aos fluxos existentes. A aprovação 01E alcança apenas revisão e preparo local no fluxo independente. A solicitação de emissão, a concessão API10, o despacho, a recuperação de documentos e o recebimento seguem os controles específicos existentes. A autorização MTR-HOM-02 exige a intenção, referência e hashes do snapshot e do payload.
