# Compra com cotação de frete e SIGOR-MTR

> Atualizações de 29/11/2026: o fluxo de frete atual está em
> [Cotação aberta](COTACAO_ABERTA_CONFIRMACAO_CARGA.md); a identificação por nome
> e matrícula e o avanço automático do MTR estão em
> [Responsável e etapas do MTR](MTR_RESPONSAVEL_E_AVANCO_ETAPAS.md).
> Este documento preserva o registro da etapa anterior.

Etapa implementada em 27–28/11/2026. Pagamentos novos com frete exigem `DEBUG=True` e gateway `sandbox`. O repasse à transportadora permanece **em aberto**, sem transferência, split ou saldo financeiro fictício.

## Fluxo implementado

1. A compradora cria o pedido com `fulfillment=quote` e endereço completo. O servidor reserva a quantidade e abre uma solicitação de transporte.
2. A vendedora confirma origem, peso, cubagem, volumes e condições de carregamento na auditoria de fretes.
3. A compradora convida transportadoras cadastradas. Cada convidada envia sua própria proposta autenticada.
4. A compradora compara preço, prazo e condições, revisa material + frete e confirma uma proposta. Escolha ainda não é contratação.
5. O Pix de homologação fica pendente até confirmação pelo backend. Só então o servidor contrata a proposta e abre o rascunho do MTR para a geradora.
6. A geradora revisa participantes, unidades, quantidade ambiental, códigos, fontes e evidências. O sistema preserva a revisão individual e a autorização específica da intenção SIGOR.
7. A API de homologação emite o manifesto; o PDF recuperado é compartilhado privadamente com vendedora, compradora e transportadora contratada. A vendedora imprime o documento antes da coleta.
8. A transportadora informa a entrega; a compradora confirma o recebimento comercial. O destinador habilitado registra separadamente o recebimento ambiental.

Não se presume que a compradora seja destinadora. O material comercial e sua unidade não são convertidos automaticamente em quantidade ambiental. Cenários com armazenador temporário, resíduos condicionais/perigosos que exijam dados adicionais e outros sistemas estaduais continuam fora deste contrato restrito de emissão.

## Cadastro necessário e fontes oficiais

Pesquisa em 27/11/2026:

- [Manual de integração SIGOR-MTR v1.15, 21/08/2024](https://cetesb.sp.gov.br/aguas-subterraneas/wp-content/uploads/sites/38/2021/03/SIGOR-MTR-Manual-de-Integracao-Web-Service.pdf): descreve autenticação, catálogos, emissão, PDF, consulta e recebimento. O `gettoken` utiliza CPF do usuário, senha e código da unidade. O manual orienta cadastros fictícios no ambiente de homologação, seguindo o processo de cadastro do sistema.
- [Portal de homologação](https://mtr-hom.cetesb.sp.gov.br/): iniciar pelo cadastro de usuário e depois cadastrar/vincular o empreendimento nos papéis ambientais necessários. Confirme o ambiente antes de preencher dados.
- [Manual do usuário CETESB, 30/03/2026](https://mtr.cetesb.sp.gov.br/assets/pdf/Manual_MTR_CETESB_20260330.pdf): consultar cadastro e acesso nas páginas 8–20; emissão/impressão nas páginas 21–28; recebimento pelo destinador nas páginas 35–41. Os papéis e poderes de representação precisam ser conferidos pelo responsável.
- [Página oficial de Web Service](https://cetesb.sp.gov.br/sigor-mtr/web-service/): referência para acompanhar revisões do contrato. Durante a pesquisa, essa página e o download direto do manual de integração apresentaram proteção automatizada; os trechos indexados oficiais foram consultados. Não foi possível afirmar que não exista edição posterior à v1.15.
- [Serviço federal MTR](https://www.gov.br/pt-br/servicos/obter-o-documento-manifesto-de-transporte-de-residuos-mtr): contexto nacional. Credenciais SINIR e SIGOR não são intercambiáveis nesta implementação.

O projeto usa exclusivamente `https://mtrr-hom.cetesb.sp.gov.br/apiws/rest`. Não há URL de produção configurável pelo navegador. A empresa ainda **não possui cadastro de homologação**, conforme informação do usuário. Nenhum login, emissão ou recebimento governamental foi executado nesta etapa.

Antes do primeiro teste conectado, conferir a edição vigente do contrato diretamente com a CETESB, principalmente a rota da API 11 (`POST /downloadManifesto/{manNumero}`) e os retornos da API 14. A proteção do download oficial impediu a conferência integral da API 11 nesta pesquisa. As rotas implementadas ainda precisam ser validadas com a conta de homologação; um teste local com respostas simuladas não resolve essa pendência.

## Credenciais privadas

Após obter o cadastro, execute pessoalmente no servidor, em terminal interativo:

```powershell
python manage.py mtr_configurar_credenciais --referencia SIGOR_GERADORA_HOM --destino C:\pasta-privada\sigor-geradora.json
```

O comando pede CPF, senha e unidade sem eco. Não recebe senha por argumento, não sobrescreve arquivo, não aceita destino dentro do repositório e não faz HTTP. Guarde o arquivo em pasta acessível somente à conta do servidor; no Windows confira a ACL dessa pasta.

Configure `MTR_SIGOR_CREDENCIAIS_ARQUIVO` com esse caminho. Alternativamente, o provedor existente aceita as variáveis privadas `<REFERENCIA>_CPF_CNPJ`, `<REFERENCIA>_SENHA`, `<REFERENCIA>_UNIDADE`. Nunca usar prefixo `VITE_`, enviar senhas pelo chat ou versionar os valores.

Use [o exemplo de configuração sem segredos](./sigor-configuracao.exemplo.json) para definir `MTR_SIGOR_CONFIGURACAO_ARQUIVO`. Substitua os identificadores pelos dados conferidos do servidor isolado, empresas e operadores. A identidade PostgreSQL de homologação inclui nome, host, porta e `system_id`; não copie esses valores de outro ambiente.

Reutilizar os comandos existentes `mtr_vincular_operador`, `mtr_preparar_homologacao` e `mtr_conceder_api10`, consultando `--help`. O vínculo inicial não concede permissões. O administrador precisa conferir representação e revisão ambiental individual. `MTR_SIGOR_CADASTRO_API10` aponta para `cadastro-api10.json` de metadados, sem senha; `MTR_SIGOR_LIBERACAO_API10` aponta para a liberação específica de intenção/hashes gerada após concessão. A chave própria `MTR_SIGOR_API10_CHAVE_B64` pertence ao servidor. A autorização Q2 não substitui autorização de emissão.

A liberação das APIs de documento/recebimento é independente da emissão. `MTR_SIGOR_CONTAS_RECEBIMENTO` deve identificar operador e unidade **do destinador**. Timeout ou retorno parcial de recebimento deixam o resultado indeterminado e bloqueiam nova tentativa: conferir o resultado na CETESB antes de qualquer intervenção administrativa.

Formato de cada entrada de `MTR_SIGOR_CONTAS` (chave é o ID da empresa no ZenWaste): `unidade` inteiro, `gerador_cnpj` com 14 dígitos, `credencial_ref` com a referência privada e `operador_id` com o vínculo individual. Em `MTR_SIGOR_CONTAS_RECEBIMENTO`, usar `unidade`, `credencial_ref` e `operador_id` do destinador. Para múltiplas contas, o arquivo privado de credenciais pode conter uma entrada por referência; não misturar senhas no arquivo de configuração sem segredos.

## Reserva, estoque e compatibilidade

`ZENWASTE_QUOTE_RESERVATION_MINUTES` controla a janela inicial (padrão 24 horas). A escolha reduz o prazo ao menor valor entre a validade da cotação e a janela de pagamento existente. Cancelamento/expiração encerram a cotação e liberam a reserva. A cotação não pode ser alterada durante o pagamento.

A baixa do estoque mantém o comportamento contábil já existente do projeto: ocorre uma vez no pagamento confirmado. Coleta e recebimento possuem registros físicos separados. Alterar a baixa para a expedição exige uma etapa própria de evolução do estoque.

Fretes legados/avulsos continuam sob contratação da vendedora. As novas migrations são aditivas para contratação/documentos e ampliam o vínculo de MTR de homologação ao frete pago. Não aplicá-las ao banco compartilhado sem o procedimento de implantação da equipe.

## Rotas novas

- `POST /api/orders/{pedido}/shipping/select/`: compradora confirma proposta e total; exige `Idempotency-Key`.
- `POST /api/fretes/{frete}/preparar-carga/`: vendedora libera a carga para cotação.
- `POST /api/fretes/{frete}/informar-entrega/`: transportadora contratada informa entrega, após coleta.
- `GET /api/mtr/fretes/{frete}/documento/`: PDF privado aos participantes comerciais autorizados.
- `POST /api/mtr/fretes/{frete}/documento/`: geradora recupera PDF com operador individual autorizado.
- `POST /api/mtr/fretes/{frete}/recebimento/`: destinadora habilitada registra baixa de homologação; exige operador e chave UUID.

## Verificação

Executar a suíte somente em PostgreSQL descartável usando `python -B -m fretes.executar_testes_postgresql pedidos.test_fluxo_frete pedidos.tests fretes mtr.testes`. O executor cria um banco aleatório, bloqueia conexões ao principal e remove o banco ao terminar. Testes locais usam transporte governamental simulado: não comprovam aceite da CETESB. O teste real ainda depende do cadastro, das credenciais e das evidências ambientais.

Prova em navegador: `python -B -m fretes.executar_e2e compra-frete.spec.ts`, com PostgreSQL local e navegador Playwright instalados. O executor utiliza empresas sintéticas em banco descartável e registra imagens, histórico e conferência da baixa única do estoque. Nunca executar esses cenários contra um banco compartilhado.

### Resultado da validação local

- Suíte de regressão do backend: **401 testes aprovados**, incluindo pedidos, fretes e MTR. Log local: `test-results/homologacao-backend-aprovado.log`.
- Após reforçar a integridade do PDF antes da coleta, **20 testes do novo fluxo aprovados**: incluem quatro casos adicionais de recebimento ambiental (idempotência, resultado indeterminado, permissão/configuração e recebimento comercial pendente), com a API governamental simulada. Log: `test-results/homologacao-baixa-ambiental-final.log`.
- Reteste isolado do frontend: **31 testes aprovados** nos dois arquivos que apresentaram timeouts durante a execução concorrente anterior. As demais 18 suítes já haviam passado; permanecem dois testes `todo` preexistentes. Log: `test-results/homologacao-frontend-reteste-final.log`.
- TypeScript da aplicação e ESLint dos arquivos alterados: aprovados. Logs: `test-results/homologacao-typescript-final.log` e `test-results/homologacao-eslint-final.log`.
- Prova completa no Chromium usando frontend compilado: **aprovada**. Compradora solicita duas unidades, vendedora confirma carga, transportadora cota R$ 125,50, compradora revisa R$ 129,50, simula o Pix e vê a contratação e o rascunho MTR pendente. Conferidas uma única baixa de estoque, uma proposta aprovada, ausência de erro JavaScript e ausência de rolagem horizontal na tela móvel (390 px). A coleta permanece bloqueada enquanto não houver PDF oficial. Log: `test-results/homologacao-e2e-compilado.log`; imagens e persistência: `test-results/comunicacao-test_zenwaste_fretes_e2e_0ab8b91ad9c7/`.
- A compilação usada nessa prova foi aprovada. Permanecem avisos de Browserslist desatualizado e de tamanho de bundle; não impedem a execução. O executor do novo cenário compila em uma pasta isolada dentro dos resultados, evitando o timeout observado com o carregamento inicial dos módulos do servidor de desenvolvimento.

As migrations `pedidos.0009` e `mtr.0006` foram aplicadas somente ao PostgreSQL local `zenwaste_local` em `127.0.0.1:55432`, após backup em `.workspace/backend-local/backups/antes-fluxo-frete-mtr-20261127-214633.dump`. O banco compartilhado da equipe não foi migrado.
