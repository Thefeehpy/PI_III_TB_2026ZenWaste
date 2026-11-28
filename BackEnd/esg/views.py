from datetime import date
from decimal import Decimal, localcontext
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.response import Response
from autenticacao.servicos import VisaoAPIZenWaste, exigir_empresa
from produtos.models import Produto
from fretes.models import ConfirmacaoEntrega
from .models import RegistroReaproveitamento
from .serializers import SerializadorRegistro


def registros_empresa(empresa):
    return RegistroReaproveitamento.objects.filter(empresa=empresa).select_related('produto__categoria')


class Registros(VisaoAPIZenWaste):
    def post(self, request):
        empresa, erro = exigir_empresa(request)
        if erro:
            return erro
        serializer = SerializadorRegistro(data=request.data, context={'empresa': empresa})
        serializer.is_valid(raise_exception=True)
        serializer.save(empresa=empresa)
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class RegistroDetalhe(VisaoAPIZenWaste):
    def patch(self, request, pk):
        empresa, erro = exigir_empresa(request)
        if erro:
            return erro
        registro = get_object_or_404(registros_empresa(empresa), pk=pk)
        serializer = SerializadorRegistro(registro, data=request.data, partial=True, context={'empresa': empresa})
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)

    def delete(self, request, pk):
        empresa, erro = exigir_empresa(request)
        if erro:
            return erro
        get_object_or_404(registros_empresa(empresa), pk=pk).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class Relatorio(VisaoAPIZenWaste):
    def get(self, request):
        empresa, erro = exigir_empresa(request)
        if erro:
            return erro
        inicio, fim = request.query_params.get('inicio', ''), request.query_params.get('fim', '')
        try:
            inicio_data = date.fromisoformat(inicio) if inicio else None
            fim_data = date.fromisoformat(fim) if fim else None
        except ValueError:
            return Response({'message': 'Informe datas válidas no formato AAAA-MM-DD.'}, status=400)
        if inicio_data and fim_data and inicio_data > fim_data:
            return Response({'message': 'A data inicial não pode ser posterior à final.'}, status=400)
        registros = registros_empresa(empresa)
        if inicio_data:
            registros = registros.filter(data__gte=inicio_data)
        if fim_data:
            registros = registros.filter(data__lte=fim_data)
        itens = SerializadorRegistro(registros, many=True, context={'empresa': empresa}).data
        with localcontext() as contexto:
            contexto.prec = 50
            total = sum((Decimal(item['quantidade_kg']) for item in itens), Decimal('0'))
            evitados = [Decimal(item['co2_evitado_kg']) for item in itens if item['co2_evitado_kg'] is not None]
            transporte = [Decimal(item['co2_transporte_kg']) for item in itens if item['co2_transporte_kg'] is not None]
            total_evitado = sum(evitados, Decimal('0')) if evitados else None
            total_transporte = sum(transporte, Decimal('0')) if transporte else None
            categorias = {}
            for item in itens:
                categorias[item['categoria']] = categorias.get(item['categoria'], Decimal('0')) + Decimal(item['quantidade_kg'])
        produtos = Produto.objects.filter(empresa=empresa, ativo=True).select_related('categoria').order_by('nome_residuo')
        entregas = ConfirmacaoEntrega.objects.filter(frete__empresa_vendedora=empresa).select_related('frete')
        if inicio_data:
            entregas = entregas.filter(confirmado_em__date__gte=inicio_data)
        if fim_data:
            entregas = entregas.filter(confirmado_em__date__lte=fim_data)
        completas = ressalvas = sem_massa = 0
        massa_entregue = Decimal('0')
        for entrega in entregas:
            if entrega.tipo_recebimento != 'completo':
                ressalvas += 1
                continue
            completas += 1
            frete = entrega.frete
            if frete.peso_toneladas is not None:
                massa_entregue += frete.peso_toneladas * 1000
            elif frete.unidade.strip().lower() == 'kg':
                massa_entregue += frete.quantidade
            elif frete.unidade.strip().lower() in ('t', 'ton', 'tonelada', 'toneladas'):
                massa_entregue += frete.quantidade * 1000
            else:
                sem_massa += 1
        return Response({
            'empresa': empresa.razao_social, 'inicio': inicio, 'fim': fim,
            'resumo': {'quantidade_kg': str(total), 'registros': len(itens),
                       'co2_evitado_kg': format(total_evitado, 'f') if total_evitado is not None else None, 'registros_com_fator_evitado': len(evitados),
                       'co2_transporte_kg': format(total_transporte, 'f') if total_transporte is not None else None, 'registros_com_transporte': len(transporte)},
            'categorias': [{'nome': nome, 'quantidade_kg': str(valor)} for nome, valor in sorted(categorias.items())],
            'registros': itens,
            'operacao': {'entregas_completas': completas, 'entregas_com_ressalva': ressalvas,
                         'massa_entregue_kg': str(massa_entregue) if completas > sem_massa else None,
                         'entregas_sem_massa': sem_massa},
            'produtos': [{'id': p.pk, 'nome': p.nome_residuo, 'categoria': p.categoria.nome_material} for p in produtos],
        })
