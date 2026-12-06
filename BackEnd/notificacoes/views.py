from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers
from rest_framework.response import Response

from autenticacao.servicos import VisaoAPIZenWaste, exigir_empresa
from .models import Notificacao
from .pendencias import contar_pendencias


class LeituraSerializer(serializers.Serializer):
    read = serializers.BooleanField()


def serializar(notificacao):
    pedido = notificacao.pedido
    pagamento = notificacao.tipo == "pedido_pago"
    destino = notificacao.destino
    if pedido and not destino:
        if pedido.modalidade_entrega == "pickup":
            destino = "/dashboard/coletas"
        else:
            frete = next(iter(pedido.fretes.all()), None)
            destino = f"/dashboard/freight-audit?frete={frete.pk}" if frete else "/dashboard/freight-audit"
    resumo = {
        "id": str(notificacao.id), "type": notificacao.tipo,
        "simulated": notificacao.simulada, "createdAt": notificacao.criado_em,
        "readAt": notificacao.lida_em,
        "title": notificacao.titulo or ("Pagamento confirmado" if pagamento else "Novo pedido recebido"),
        "description": notificacao.descricao or (f"Atualização do pedido {pedido.numero}." if pedido else "Atualização da empresa."),
        "target": destino or "/dashboard",
    }
    if pedido is None:
        return resumo
    return {
        **resumo,
        "id": str(notificacao.id),
        "type": notificacao.tipo,
        "simulated": notificacao.simulada,
        "createdAt": notificacao.criado_em,
        "readAt": notificacao.lida_em,
        "order": {
            "id": str(pedido.id), "number": pedido.numero,
            "status": pedido.situacao, "statusLabel": pedido.get_situacao_display(),
            "material": pedido.nome_material_negociado,
            "category": pedido.categoria_material_negociado,
            "description": pedido.descricao_material_negociado,
            "quantity": str(pedido.quantidade), "unit": pedido.unidade_material_negociado,
            "unitPrice": str(pedido.preco_unitario), "total": str(pedido.valor_total),
            "buyerCompany": pedido.empresa_compradora.razao_social,
            "buyerName": pedido.nome_comprador, "buyerEmail": pedido.email_comprador,
            "buyerDocument": pedido.documento_comprador, "buyerPhone": pedido.telefone_comprador,
            "delivery": pedido.modalidade_entrega, "pickupDate": pedido.data_coleta,
            "pickupStatus": pedido.situacao_coleta, "paidAt": pedido.pago_em,
        },
    }


class ListaNotificacoes(VisaoAPIZenWaste):
    def get(self, request):
        empresa, erro = exigir_empresa(request)
        if erro:
            return erro
        try:
            pagina = int(request.query_params.get("page", "1"))
            if pagina < 1 or pagina > 1000000:
                raise ValueError
        except ValueError:
            return Response({"message": "Informe uma página válida."}, status=400)
        consulta = Notificacao.objects.filter(empresa=empresa)
        total = consulta.count()
        nao_lidas = consulta.filter(lida_em__isnull=True).count()
        inicio = (pagina - 1) * 20
        itens = consulta.select_related("pedido__empresa_compradora").prefetch_related("pedido__fretes")[inicio:inicio + 20]
        resposta = Response({"items": [serializar(item) for item in itens], "unreadCount": nao_lidas,
                             "total": total, "page": pagina, "hasNext": inicio + 20 < total,
                             "pendingCounts": contar_pendencias(empresa, request.headers.get("X-MTR-Actor-Token", ""))})
        resposta["Cache-Control"] = "private, no-store"
        return resposta


class NotificacaoDetalhe(VisaoAPIZenWaste):
    def patch(self, request, pk):
        empresa, erro = exigir_empresa(request)
        if erro:
            return erro
        notificacao = get_object_or_404(Notificacao.objects.filter(empresa=empresa), pk=pk)
        serializer = LeituraSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        lida = serializer.validated_data["read"]
        if lida and notificacao.lida_em is None:
            notificacao.lida_em = timezone.now()
        elif not lida:
            notificacao.lida_em = None
        notificacao.save(update_fields=["lida_em"])
        return Response({"id": str(notificacao.id), "readAt": notificacao.lida_em})


class MarcarTodasLidas(VisaoAPIZenWaste):
    def post(self, request):
        empresa, erro = exigir_empresa(request)
        if erro:
            return erro
        atualizadas = Notificacao.objects.filter(empresa=empresa, lida_em__isnull=True).update(lida_em=timezone.now())
        return Response({"updated": atualizadas})
