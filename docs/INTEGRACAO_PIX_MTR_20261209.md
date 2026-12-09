# Integracao Pix/Intelligence com MTR

Base preservada: `feature/mtr-destinadora` em `48b876e37091761299cf353767d25b235488e774`. Origem recebida: `origin/feature/pix-intelligence-greis-20261208` em `0f2d157`.

A integracao foi feita em `feature/integracao-pix-mtr-20261209`, em worktree separada. A branch original do MTR e a versao publicada no Render permanecem preservadas. Existe tambem a referencia local `backup/mtr-antes-pix-20261209`.

Conflitos resolvidos mantendo:

- Cadastro publico de transportadoras com o novo vinculo usuario/empresa, confirmacao de senha e contrato canonico `tipoCadastro`; compatibilidade com `perfil` permanece no servidor.
- Pagamento sandbox hospedado ja existente, com bloqueio adicional para impedir simulacao legada em pedidos com financeiro duravel versao 2.
- Jornada atual do MTR, retirada propria, fichas por empresa, seletores conectados, PDF/impressao e Minha empresa. Reaproveitamento comercial, capturas locais verificadas e conferencia comercial da outra branch foram incorporados.
- Normalizacao de descricoes copiadas e erros por campo, junto aos novos campos de capturas/vinculos/justificativa.
- Retirada pela compradora reconhecida como transporte proprio tambem pelo novo preenchimento comercial. Quantidade e comparada com a remessa; a interface conectada tambem bloqueia emissao se a quantidade nao estiver regularizada.
- Declaracoes com fonte/evidencia do fluxo MTR anteriormente publicado continuam permitidas; capturas explicitamente selecionadas continuam sujeitas a integridade, empresa, relacoes e descricao resolvida pelo servidor. A integracao nao transforma declaracao manual em resposta da API.
- Um unico BrowserRouter com notificacoes e todas as rotas atuais, alem das rotas Pix/Intelligence novas.

Validacao: build e TypeScript aprovados; testes direcionados de frontend e PostgreSQL descartavel documentados no handoff do Super Brain. Os testes usam transportes falsos, sem pagamentos, emissao ou baixa governamental reais. Os testes de interface foram ajustados para os nomes e a etapa de conferencia do layout preservado.

Sem deploy, migracao em banco publicado, mudanca de variaveis ou ativacao de Asaas. Esta branch traz migrations novas de cadastro/financeiro; sua aplicacao em ambiente compartilhado exige revisao e procedimento proprio. A integracao de Git nao certifica um pagamento Asaas ou MTR real.
