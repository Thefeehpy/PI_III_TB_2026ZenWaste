# Documentação central do ZenWaste

## Assistente de compra no marketplace

O campo “Descreva o que você precisa” consulta `POST /api/marketplace/assistant/`
com `{"message": "Preciso de 500 kg de plástico, orçamento de R$ 2.000 para o material"}`.
Pode ser usado por visitantes sem login e utiliza a configuração Gemini existente no backend
(`GEMINI_API_KEY` e `GEMINI_MODEL`). Nenhuma migração é necessária.

A IA interpreta material, quantidade, unidade, orçamento do material e requisitos técnicos.
O backend compara títulos/categorias de anúncios ativos (excluindo os próprios quando há uma empresa logada), descarta
ofertas vencidas ou sem saldo e retorna até três opções ordenadas pelo custo do material.
Converte g/kg/t e calcula valores com Decimal; unidades incompatíveis são descartadas.
O orçamento é comparado apenas com o custo do material. Frete, destino e condições
de entrega são tratados em outro fluxo e não participam da busca do assistente.
Requisitos técnicos são apresentados para confirmação, sem garantir adequação ao uso. Pedidos incompletos geram
perguntas para o usuário complementar o texto e buscar novamente. A consulta não
reserva estoque; o botão de compra segue para o checkout existente, que exige login.

Falhas de interpretação ou indisponibilidade do Gemini retornam mensagem explícita,
mantendo os filtros convencionais disponíveis. Limite: seis consultas por minuto por IP.
Somente o texto do pedido é enviado ao Gemini; o catálogo é consultado localmente.

Validação: `python manage.py test comercializacao.test_assistente` no `BackEnd` e
`npm test -- src/components/AssistenteCompra.test.tsx` na raiz do projeto.

Para popular o banco local com oito anúncios fictícios, execute
`python manage.py seed_assistente_compra` no `BackEnd` (exige `DEBUG=True`).
O comando cria uma empresa de demonstração sem senha de acesso e ofertas com
o prefixo `[Teste IA]`, incluindo plásticos em kg e toneladas, papelão, alumínio
e vidro. Pode ser repetido sem duplicar ou redefinir os anúncios existentes.
Exemplo de busca: “Preciso de 500 kg de plástico para fabricar vasos,
com orçamento de até R$ 2.000 para o material”. Os lotes de plástico
permitem comparar preços e verificar exclusões por quantidade e orçamento.

Documentos, diagramas, decisões e evidências: [00_INDICE.md](../../documentacao_zenwaste/00_INDICE.md).
Destino: D:\SI\6_SEMESTRE_FHO\documentacao_zenwaste.

O backend utiliza exclusivamente PostgreSQL. A tela de auditoria de fretes agora utiliza a API persistente, com CT-e versionado, divergências, retirada e recebimento independentes da conclusão da auditoria. A inspeção atual encontrou `fretes.0001_initial` e `0002_resolucao_divergencia_cancelamento` já aplicadas no banco principal; esta tarefa não executou migrations nesse banco. Os testes usam PostgreSQL descartável. Arquitetura e contratos estão em [Auditoria de Fretes](BackEnd/fretes/README.md); implementação, validações e limitações estão no [relatório de finalização](RELATORIO_FINAL_FRETES.md). O conteúdo anterior abaixo foi preservado como referência histórica; consulte os registros atuais antes de executar instruções antigas.

---

ZenWaste
Plataforma B2B para gestao interna de residuos industriais, marketplace e inteligencia de mercado.
Entrega - Programacao para Web
Este repositorio contem uma API Django funcional para cadastro de empresas, gestao de estoque de residuos, publicacao de anuncios e consulta de inteligencia de mercado.
Produto viavel entregue:
API funcional com CRUD da entidade principal Produto (item de estoque).
Modelagem de dados com entidades principais: Empresa, Produto, estoque.
Conexao com banco SQLite em ambiente local, configurada em back-end/app/settings.py.
Rotas REST em JSON para criar, listar, detalhar, editar e excluir registros.
Estrutura da API
Backend:
back-end/
    app/
        settings.py
        urls.py

    empresas/  #Valores recebidos e serialização dos dados de empresa, estabelecimento do CRUD
        models.py 
        serializers.py
        views.py        
    estoque/   #Valores recebidos e serialização dos dados de estoque, estabelecimento do CRUD e importação da chave estrangeira de Produto

        models.py
        serializers.py
        views.py
    produtos/ #Valores recebidos e serialização dos dados de estoque, estabelecimento do CRUD
        models.py
        serializers.py
        views.py

## Modelagem de dados

Entidades principais:

- `Empresa`: perfil da empresa, ligado ao usuario do Django.
- `Produto`: entidade principal do CRUD; representa um residuo no estoque.
- `estoque`: representação da quantidade de produtos existentes na empresa


## Rodando o backend Django

cd back-end python -m venv .venv .\.venv\Scripts\Activate.ps1 pip install -r requirements.txt python manage.py migrate python manage.py seed_demo_data python manage.py runserver 127.0.0.1:8000
## Rotas principais da API

Base local:

```text
http://127.0.0.1:8000/empresa
Autenticacao

Metodo
Rota
Descricao
GET
/empresa/
Retorna perfil da empresa autenticada
PUT
/empresa/
Atualiza perfil da empresa autenticada
PATCH
/empresa/
Atualiza a empresa atual
DELETE
/empresa/
Deleta a empresa atual
CRUD principal - Produto

Metodo
Rota
Descricao
GET
/produto/
Retorna perfil do produto autenticado
PUT
/produto/
Atualiza perfil do produto autenticado
PATCH
/produto/
Atualiza o produto atual
DELETE
/produto/
Deleta o produto atual
Rotas complementares de estoque:

Metodo
Rota
Descricao
GET
/estoque/
Lista os produtos cadastrados nesse estoque
Testando no Postman
1. empresa
get (http://127.0.0.1:8000/empresa/pk)
{
  {
        "id_empresa": 1,
        "cnpj": "34312163000121",
        "razao_social": "Empresa do zé",
        "telefone_whatsapp": "19999990000",
        "data_cadastro": "2026-04-13",
        "descricao_segmento": "Metalurgica",
        "email": "empresadoze@gmail"
    }
2. produto
POST (http://127.0.0.1:8000/produto)
{
     "id_produto": 2,
        "tipo_produto": "Aluminio",
        "status": "V",
        "data_registro": "2026-04-13",
        "quantidade": "5.000",
        "descricao_produto": "Cavaco de aluminio"
    }
