# Integração FIN-04 com Django em ambiente MOCK

Tarefa `FIN04-API-20261203`, agente `codex-greis-win01`, 03/12/2026. A claim foi publicada no Super Brain em `647034a40ec3795290965a1877ff20d861242883` antes das alterações. A base de composição `13bf40afd51fed713c447321c49d6eb31a6be969` parte do #44 (`a161811` sobre `backend-pg` `cc201ce`) e contém os dois commits do #40 (`7d346e9`) aplicados com `cherry-pick -x` após aprovação. O PR da integração compara com essa base. O adaptador do #43 (`b9da417`) é uma dependência posterior para o ensaio com o provedor. [PR #40](https://github.com/Thefeehpy/PI_III_TB_2026ZenWaste/pull/40) · [PR #43](https://github.com/Thefeehpy/PI_III_TB_2026ZenWaste/pull/43) · [PR #44](https://github.com/Thefeehpy/PI_III_TB_2026ZenWaste/pull/44)

## Teste manual

1. Abra **http://localhost:8083/checkout/hospedado** e escolha **Entrar com a empresa compradora**. Use a conta de fixture `fin04-a@example.test` e a senha pública de teste `ZenWaste-FIN04-local!`.
2. No painel **Consultar pedido**, informe `00000000-0000-4000-8000-000000000409` e clique em **Revisar pedido**. Este pedido foi reservado para o teste manual. A revisão apresenta 10 kg, material de R$ 20,00, recebedora sintética e frete de R$ 125,50 em separado.
3. Clique em **Iniciar checkout MOCK** e em **Ir ao checkout local simulado**. Clique em **Simular retorno à aplicação**. O retorno contém `approved=true` e a tela continua aguardando pagamento. Recarregue e confira o mesmo identificador de tentativa.
4. Para observar conciliação pendente, rode `evento <pedido> receber` pela CLI abaixo e clique em **Consultar pagamento**. Rode `evento <pedido> confirmar` para processar a inbox e consulte de novo. O Django confirma o material fictício, com o frete ainda como obrigação separada.
5. A opção **Abrir pedido de demonstração** usa o cenário local do #44. Para validar Django e PostgreSQL, use **Consultar pedido** e observe o aviso **Ensaio conectado · ambiente MOCK**.

### Reiniciar os serviços neste workspace

O PostgreSQL descartável usa `127.0.0.1:55479`. O cluster `7715091291984506872` foi criado exclusivamente em `.zenwaste-agent/fin04-api/pgdata`. Se estiver parado, inicie apenas esse diretório com `pg_ctl`.

```powershell
$pi = 'C:\Users\greis\Documents\gustavo\PI'
$wt = Join-Path $pi 'zenwaste-fin04-api-greis-20261203'
$py = Join-Path $pi 'PI_III_TB_2026ZenWaste/.venv/Scripts/python.exe'
$isolado = Join-Path $pi '.zenwaste-agent/fin04-api'
$pgdata = Join-Path $isolado 'pgdata'
$pgbin = 'C:/Program Files/PostgreSQL/17/bin'

# Execute apenas se este cluster estiver parado.
& "$pgbin/pg_ctl.exe" -D $pgdata -l (Join-Path $isolado 'postgres.log') -o '-h 127.0.0.1 -p 55479' -w start
& "$pgbin/pg_controldata.exe" $pgdata | Select-String 'Database system identifier'

Set-Location "$wt/BackEnd"
$ensaio = @('-X','utf8','-B','-m','pedidos.ensaio_fin04.executar','--system-id','7715091291984506872','--data-dir',$pgdata)
& $py @ensaio preparar
& $py @ensaio servir
```

Em outra janela, inicie o Vite na raiz da worktree.

```powershell
Set-Location C:\Users\greis\Documents\gustavo\PI\zenwaste-fin04-api-greis-20261203
$env:VITE_API_URL = 'http://127.0.0.1:8003/api'
$env:VITE_FIN04_CHECKOUT_MOCK = 'true'
npm run dev -- --host localhost --port 8083 --strictPort
```

Para simular a chegada do resultado do provedor, use a mesma preparação da CLI em uma terceira janela.

```powershell
$pedido = '00000000-0000-4000-8000-000000000409'
& $py @ensaio evento $pedido receber
# Consulte na tela para observar a conciliação pendente.
& $py @ensaio evento $pedido confirmar
& $py @ensaio auditar $pedido
```

Em outro computador, use um diretório novo e vazio para o `pgdata` com `initdb -D <diretório> -U fin04_api_owner --auth=trust --locale=C --encoding=UTF8`. Restrinja o servidor ao loopback e à porta 55479, confira o novo identificador com `pg_controldata` e use-o no argumento `--system-id`. O executor verifica identidade, diretório, endereço, porta, papel e lista de bancos antes de configurar Django. O backend usa os requisitos Python do projeto, e o frontend usa as dependências do lockfile. `preparar` é idempotente por lote e preserva os pedidos já criados. Para gerar outro conjunto vazio de tentativas, passe um novo número ao comando, como `preparar 12345`, e use os IDs impressos.

## Contrato e estados

O perfil de ensaio configura uma fábrica MOCK local. Os endpoints ficam fechados por padrão e exigem o perfil de desenvolvimento para operar. Em cada endpoint a identidade vem do token da sessão e é conferida contra a empresa compradora ativa. Pedido, tentativa e obrigação precisam pertencer ao mesmo escopo. A API retorna o mesmo `404` para um recurso inexistente ou fora desse escopo, `401` para sessão inválida e `Cache-Control: no-store` nas respostas.

| Método | Resposta e condições |
| --- | --- |
| `GET /api/orders/{id}/checkout-review/` | Item, quantidade, empresa, material em centavos BRL, recebedora e frete separados. Retorna `snapshot_digest` e `replay_permitido`. |
| `POST /api/orders/{id}/checkout/` | Aceita corpo com `finalidade: "material"` e `snapshot_digest`, além de `Idempotency-Key` em formato UUID. Retorna `200` com sessão conhecida ou `202` com a mesma tentativa em conciliação. Entradas fora do contrato retornam `400`. Revisão, reserva ou obrigação incompatíveis retornam `409`. |
| `GET /api/orders/{id}/payment-status/` | Tentativa atual, valor observado na confirmação, última conferência e pendências. Sem tentativa, retorna `null` no campo `tentativa`. |
| `GET /api/orders/{id}/checkout/{tentativa_id}/` | Recupera a tentativa do pedido autorizado. Retorna URL local somente quando o servidor pode liberar a sessão. |

- `snapshot_digest` é o SHA-256 de `zw-int-snapshot-v1` reutilizado da FIN-02. O servidor recalcula a revisão no pedido travado e confere a obrigação congelada ao repetir. O valor do frete fica fora do digest financeiro do material. Um digest incompatível nunca substitui a tentativa existente.
- `redirect_confirmado` exige sessão persistida do fake no mesmo namespace, tentativa elegível, reserva vigente e ausência de pendências. O cliente aceita apenas o caminho local exato de pedido e tentativa para MOCK. O simulador conectado volta ao status e não altera o pagamento. Uma confirmação local exige registro financeiro, checkpoint completo e efeito de material aplicado, sem pendências de conciliação ou fatos posteriores.
- `replay_permitido` informa se o servidor permite tentar o despacho ou a recuperação nas condições atuais. Com tentativa existente, considera o lease, o limite de tentativas e o intervalo do retry. O React preserva a chave e o corpo, atualiza a autorização antes de repetir e usa o mesmo contexto. O POST revalida o estado sob lock, pois a autorização é uma leitura.

Os GETs leem em PostgreSQL `REPEATABLE READ READ ONLY`. O POST grava a intenção e a outbox antes da primeira chamada ao fake. A ordem de locks segue pedido, obrigação, tentativa, despacho e, onde necessário, produto, anúncio e reserva. O adapter roda após o commit. A observação é avaliada no instante posterior à consulta, pois o provedor pode registrar o recurso depois da concessão do lease. Em resposta perdida, a próxima operação consulta o recurso pela referência original antes de qualquer criação idempotente. A confirmação chega à inbox pela CLI local e passa pela conciliação persistida da FIN-02.

O frontend autenticado usa o cliente HTTP existente, descarta respostas antigas por empresa e versão da sessão e mantém a demonstração como escolha explícita. O modo conectado exige `VITE_FIN04_CHECKOUT_MOCK=true` em desenvolvimento. Uma falha na API permanece visível no fluxo conectado. A confirmação MOCK permanece inelegível pelo filtro financeiro do Intelligence. A verificação usa a fonte persistida da FIN-02 sobre o mesmo pedido confirmado no E2E.

O schema é o herdado do #40. A integração reaproveita a política comercial da FIN-02, incluindo o cumprimento do material separado do frete. O escopo desta entrega termina no ensaio local. Credenciais, webhook público, acesso oficial ao provedor, produção, merge e deploy estão fora do ensaio.

Os resultados e as capturas estão nas [evidências](EVIDENCIAS.md).
