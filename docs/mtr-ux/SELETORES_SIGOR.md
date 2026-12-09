# Selecao de codigos e descricoes

Em Dados ambientais, unidade, classe, estado fisico, acondicionamento e tratamento apresentam codigo e descricao juntos. Escolher uma opcao atualiza ambos os valores e a referencia de origem; nao salva, revisa nem envia o manifesto.

A geradora precisa ter sua unidade informada nos dados salvos do MTR e conexao SIGOR ativa nessa unidade. O endpoint privado `GET /api/mtr/sigor/rascunhos/{id}/catalogos/{operacao}/` admite apenas unidades-medida, tratamentos, estados-fisicos, classes-por-residuo e acondicionamentos-por-estado. As duas ultimas exigem `parametro` com codigo do residuo e estado fisico, respectivamente. Nao recebe credenciais nem URLs do navegador.

O servidor valida a empresa proprietaria do manifesto, ambiente de homologacao e conexao direta da geradora. Reutiliza o cliente de leitura SIGOR com rotas/metodos fixos e normalizacao restrita a codigo/descricao. Cache de cinco minutos e segregado por conexao, data de verificacao, digest da cifra, operacao e parametro. Revogacao e conferida mesmo em cache hit. Tokens sao descartados e nunca publicados.

Classe acompanha o residuo selecionado; acondicionamento acompanha o estado fisico. Ao mudar residuo/estado, o campo dependente e limpo. Mudanca de unidade sem correspondencia com a unidade anterior/negociada limpa a quantidade, sem conversao automatica. A ficha da empresa segue disponivel para reutilizar classificacoes declaradas previamente.

Se a API estiver indisponivel, mostra erro com nova consulta e preserva preenchimento manual em Conferir codigo e fonte. Listas do SIGOR nao aprovam classificacao, tratamento ou habilitacao ambiental. Os comprovantes e revisao permanecem necessarios.
