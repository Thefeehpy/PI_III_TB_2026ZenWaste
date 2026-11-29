"""Adaptadores HTTP: autenticação explícita, contratos e paginação."""

import uuid

from django.core.paginator import InvalidPage, Paginator
from django.db.models import Count, Q
from rest_framework.response import Response

from app.excecoes import ErroRegraNegocio
from autenticacao.servicos import VisaoAPIZenWaste, exigir_empresa
from empresas.models import Empresa, PapelEmpresa
from fretes.consultas import listar_fretes_empresa, listar_fretes_portal_transportadora, listar_pedidos_disponiveis, obter_frete_empresa, secoes_portal_transportadora, separar_secao_auditoria
from fretes.models import DemandaTransporte, Frete
from fretes.permissoes import exigir_transportadora
from fretes.serializers import (
    SerializadorConsultaFretes, SerializadorDemandaTransporte, SerializadorDetalheFrete,
    SerializadorEmpresaFrete, SerializadorFrete, SerializadorPedidoDisponivel,
    SerializadorConsultaPortalTransportadora, SerializadorFretePortalTransportadora,
)
from fretes.servicos import criar_frete, executar_comando_frete


class ErroAutenticacaoFrete(ErroRegraNegocio):
    codigo_http = 401


class VisaoFretes(VisaoAPIZenWaste):
    def initial(self, requisicao, *argumentos, **opcoes):
        super().initial(requisicao, *argumentos, **opcoes)
        self.empresa, erro = exigir_empresa(requisicao)
        if erro is not None:
            raise ErroAutenticacaoFrete("Autenticação de empresa obrigatória.")

    def consulta(self):
        contrato = SerializadorConsultaFretes(data=self.request.query_params)
        contrato.is_valid(raise_exception=True)
        return contrato.validated_data

    def detalhe(self, frete):
        return SerializadorDetalheFrete(frete, context={"empresa": self.empresa}).data


def _filtrar(consulta, dados):
    if dados.get("situacao"):
        consulta = consulta.filter(situacao=dados["situacao"])
    if dados.get("transportadora_id"):
        consulta = consulta.filter(transportadora_id=dados["transportadora_id"])
    if dados.get("data_inicio"):
        consulta = consulta.filter(data_pedido__gte=dados["data_inicio"])
    if dados.get("data_fim"):
        consulta = consulta.filter(data_pedido__lte=dados["data_fim"])
    if dados.get("busca"):
        busca = dados["busca"]
        consulta = consulta.filter(
            Q(numero_pedido__icontains=busca) | Q(material__icontains=busca)
            | Q(empresa_compradora__razao_social__icontains=busca),
        )
    return consulta


def _pagina(consulta, dados, tipo, *, contexto=None):
    paginador = Paginator(consulta, dados["tamanho_pagina"])
    try:
        pagina = paginador.page(dados["pagina"])
    except InvalidPage as erro:
        raise ErroRegraNegocio({"pagina": "Página fora do intervalo disponível."}) from erro
    return {
        "resultados": tipo(pagina.object_list, many=True, context=contexto or {}).data,
        "paginacao": {
            "pagina": pagina.number, "tamanho_pagina": paginador.per_page,
            "total": paginador.count, "total_paginas": paginador.num_pages,
        },
    }


class VisaoListaFretes(VisaoFretes):
    def get(self, requisicao):
        permitidos = listar_fretes_empresa(self.empresa)
        dados = self.consulta()
        permitidos = separar_secao_auditoria(permitidos, self.empresa, dados.get("secao"))
        resposta = _pagina(_filtrar(permitidos, dados), dados, SerializadorFrete, contexto={"empresa": self.empresa})
        # Indicadores da seção permitida, independentemente da página e dos
        # filtros adicionais. Nenhuma página é reconstruída em memória.
        resposta["indicadores"] = permitidos.aggregate(**{
            nome: Count("pk", filter=Q(situacao__in=situacoes), distinct=True)
            for nome, situacoes in {
                "aguardando_classificacao": [Frete.Situacao.AGUARDANDO_CLASSIFICACAO],
                "aguardando_cotacao": [Frete.Situacao.EM_COTACAO],
                "em_andamento": [Frete.Situacao.AGUARDANDO_CONFERENCIA, Frete.Situacao.AGUARDANDO_ENTREGA],
                "divergentes": [Frete.Situacao.COM_DIVERGENCIA],
                "concluidos": [Frete.Situacao.CONCLUIDO],
                "cancelados": [Frete.Situacao.CANCELADO],
            }.items()
        })
        return Response(resposta)

    def post(self, requisicao):
        frete = criar_frete(self.empresa, requisicao.data, requisicao.headers.get("Idempotency-Key"))
        return Response(self.detalhe(frete), status=201)


class VisaoDetalheFrete(VisaoFretes):
    def get(self, requisicao, pk):
        return Response(self.detalhe(obter_frete_empresa(self.empresa, pk)))


class VisaoPortalTransportadora(VisaoFretes):
    def get(self, requisicao):
        exigir_transportadora(self.empresa)
        contrato = SerializadorConsultaPortalTransportadora(data=requisicao.query_params)
        contrato.is_valid(raise_exception=True)
        dados = contrato.validated_data
        permitidos = listar_fretes_portal_transportadora(self.empresa)
        secoes = secoes_portal_transportadora(self.empresa)
        consulta = permitidos.filter(secoes[dados["secao"]])
        materiais = list(consulta.order_by("material").values_list("material", flat=True).distinct())
        if dados.get("busca"):
            busca = dados["busca"]
            condicao = Q(numero_pedido__icontains=busca) | Q(origem__icontains=busca) | Q(destino__icontains=busca) | Q(material__icontains=busca) | Q(empresa_vendedora__razao_social__icontains=busca)
            try:
                condicao |= Q(pk=uuid.UUID(busca))
            except ValueError:
                pass
            consulta = consulta.filter(condicao)
        if dados.get("material"):
            consulta = consulta.filter(material=dados["material"])
        if dados.get("entrega_ate"):
            consulta = consulta.filter(previsao_entrega__lte=dados["entrega_ate"])
        resposta = _pagina(consulta, dados, SerializadorFretePortalTransportadora, contexto={"empresa": self.empresa})
        resposta["indicadores"] = permitidos.aggregate(**{
            nome: Count("pk", filter=secoes[secao]) for nome, secao in {
                "aguardando_cotacao": "oportunidades", "propostas_em_analise": "cotacoes",
                "fretes_contratados": "contratados", "recebimentos_pendentes": "recebimentos_pendentes",
            }.items()
        })
        resposta["materiais"] = materiais
        return Response(resposta)


class VisaoComandoFrete(VisaoFretes):
    def post(self, requisicao, pk, acao):
        frete = executar_comando_frete(
            self.empresa, pk, acao, requisicao.data, requisicao.headers.get("Idempotency-Key"),
        )
        return Response(self.detalhe(frete))


class VisaoPedidosDisponiveis(VisaoFretes):
    def get(self, requisicao):
        dados = self.consulta()
        consulta = listar_pedidos_disponiveis(self.empresa)
        if dados.get("busca"):
            consulta = consulta.filter(Q(numero__icontains=dados["busca"]) | Q(nome_material_negociado__icontains=dados["busca"]))
        return Response(_pagina(consulta, dados, SerializadorPedidoDisponivel))


class VisaoDiretorioEmpresas(VisaoFretes):
    def get(self, requisicao, papel):
        dados = self.consulta()
        consulta = Empresa.objects.filter(ativo=True, papeis__codigo=papel).only("id_empresa", "razao_social").distinct().order_by("razao_social", "pk")
        if dados.get("busca"):
            consulta = consulta.filter(razao_social__icontains=dados["busca"])
        return Response(_pagina(consulta, dados, SerializadorEmpresaFrete))


class VisaoDemandasTransporte(VisaoFretes):
    def get(self, requisicao):
        dados = self.consulta()
        permitidos = _filtrar(listar_fretes_empresa(self.empresa), dados)
        consulta = DemandaTransporte.objects.filter(frete__in=permitidos.values("pk")).select_related("frete").annotate(
            total_propostas=Count("frete__cotacoes", distinct=True),
        ).order_by("-publicada_em", "-pk")
        return Response(_pagina(consulta, dados, SerializadorDemandaTransporte))
