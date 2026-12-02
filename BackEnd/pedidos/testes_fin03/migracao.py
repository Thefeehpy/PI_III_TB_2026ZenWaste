"""Compatibilidade de legado sintético no banco exclusivo de migrations."""
from datetime import timedelta
from decimal import Decimal

from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.utils import timezone


def validar():
    assert connection.settings_dict["NAME"] == "fin03_migracao"
    executor = MigrationExecutor(connection)
    destino = ("pedidos", "0014_checkout_pro_orders_fin03")
    anterior = ("pedidos", "0012_cotacao_aberta_confirmacao_carga")
    executor.migrate([anterior])
    apps = executor.loader.project_state([anterior]).apps
    E, P, A, O, T, W = [apps.get_model(*par) for par in (("empresas", "Empresa"), ("produtos", "Produto"),
        ("anuncios", "Anuncio"), ("pedidos", "Pedido"), ("pedidos", "TentativaPagamento"), ("pedidos", "EventoWebhook"))]
    if not O.objects.filter(numero="FIN02-LEGADO").exists():
        v = E.objects.create(razao_social="Vendedora legada sintética", cnpj="00000000000001", email="v@example.test", telefone_whatsapp="11000000001", senha="sintetica")
        b = E.objects.create(razao_social="Compradora legada sintética", cnpj="00000000000002", email="b@example.test", telefone_whatsapp="11000000002", senha="sintetica")
        cat = apps.get_model("produtos", "CategoriaResiduo").objects.create(nome_material="Sintética")
        un = apps.get_model("produtos", "UnidadeMedida").objects.create(sigla="KG", descricao="Quilo")
        prod = P.objects.create(empresa=v, categoria=cat, unidade_medida=un, nome_residuo="Sintético", quantidade=100)
        a = A.objects.create(produto=prod, preco_final=2, nr_qtd=100)
        o = O.objects.create(numero="FIN02-LEGADO", empresa_compradora=b, anuncio=a, situacao="paid", quantidade=10,
            preco_unitario=2, valor_total=20, chave_idempotencia_criacao="legado", resumo_dados_criacao="a"*64,
            reserva_expira_em=timezone.now()+timedelta(days=1))
        t = T.objects.create(pedido=o, provedor="sandbox", metodo="pix", situacao="paid", chave_idempotencia="legada",
            referencia_provedor="ref-legada-sintetica", resumo_dados_requisicao="b"*64, valor_centavos=2000)
        W.objects.create(provedor="sandbox", identificador_externo="evento-legado", pagamento=t, processado=True)
    antes = (list(O.objects.values()), list(T.objects.values()), list(W.objects.values()))
    executor = MigrationExecutor(connection)
    executor.migrate([destino])
    apps2 = executor.loader.project_state([destino]).apps
    for (app, model), registros in zip((("pedidos", "Pedido"), ("pedidos", "TentativaPagamento"), ("pedidos", "EventoWebhook")), antes):
        novo = apps2.get_model(app, model)
        for registro in registros:
            assert novo.objects.values(*registro).get(pk=registro["id"]) == registro, model
    novo_t = apps2.get_model("pedidos", "TentativaPagamento").objects.get(chave_idempotencia="legada")
    assert novo_t.obrigacao_id is None and novo_t.modo == "desconhecido" and novo_t.ambiente == "desconhecido"
    assert novo_t.referencia_provedor == "ref-legada-sintetica"
    novo_w = apps2.get_model("pedidos", "EventoWebhook").objects.get(identificador_externo="evento-legado")
    assert novo_w.financeiro_versao is None and novo_w.modo == "desconhecido" and novo_w.processado
    executor = MigrationExecutor(connection)
    executor.migrate([anterior])
    executor = MigrationExecutor(connection)
    executor.migrate([destino])
    print("MIGRATION_0013_E_0014: apply/reverse/reapply OK; PKs, valores, referências e proveniência desconhecida preservados")
