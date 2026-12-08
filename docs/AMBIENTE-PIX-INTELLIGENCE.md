# Pix Asaas e ZenWaste Intelligence na mesma máquina

Esta versão reúne a base `backend-pg` de 08/12/2026, o Pix Asaas Sandbox e a interface INT-05. Use o mesmo checkout do Git para iniciar o frontend dos dois recursos.

## Abrir o Intelligence

Na raiz do repositório, instale as dependências e inicie o Vite em desenvolvimento.

```powershell
npm ci
npm run dev -- --host localhost --port 8080 --strictPort
```

Abra [Inteligência de mercado](http://localhost:8080/market-intelligence) e escolha **Modo de visualização → Demonstração · dados fictícios**. Esse modo permite testar gráficos, filtros e cenários sem login. O modo conectado depende da API descrita no [relatório da INT-05](intelligence/INT-05-20261202/RELATORIO.md). Os indicadores reais dependem das verificações financeiras e comerciais no servidor.

## Rodar o Pix Sandbox

Configure um PostgreSQL local isolado e confira o nome, host e porta do banco antes das migrations. Use [BackEnd/.env.example](../BackEnd/.env.example) como referência para o seu `BackEnd/.env`. O piloto com cotação de frete usa `ZENWASTE_DEBUG=True` e `ZENWASTE_PAYMENT_GATEWAY=sandbox`. Preencha os campos do Asaas com a conta Sandbox autorizada e configure o retorno HTTPS e o webhook pelo [roteiro Pix](../BackEnd/pedidos/ASAAS_PIX_SANDBOX.md).

Com o ambiente Python do projeto ativo, execute na pasta `BackEnd`:

```powershell
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py runserver 127.0.0.1:8000
```

Na raiz do repositório, crie um `.env.local` com `VITE_API_URL=http://127.0.0.1:8000/api` e `VITE_FIN04_CHECKOUT_ASAAS_SANDBOX=true`. Inicie o Vite com o comando acima. Entre com a compradora de teste, abra um pedido elegível em **Minhas compras** e use **Pagar material com Pix no Asaas Sandbox**. A confirmação do material e a situação do frete ficam separadas.

Cada máquina mantém seus arquivos de ambiente, credenciais, banco e origem HTTPS localmente. Use dados sintéticos no Sandbox.
