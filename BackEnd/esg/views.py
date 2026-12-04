from datetime import date
from decimal import Decimal, localcontext
import re
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.response import Response
from autenticacao.servicos import VisaoAPIZenWaste, exigir_empresa
from produtos.models import Produto
from fretes.models import ConfirmacaoEntrega
from .models import RegistroReaproveitamento
from .serializers import SerializadorRegistro
from .motor import construir_analise, periodo_anterior
from .ia import analisar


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


class InteligenciaESG(VisaoAPIZenWaste):
    def post(self, request):
        empresa, erro = exigir_empresa(request)
        if erro:
            return erro
        if not isinstance(request.data, dict) or set(request.data) - {'pergunta', 'inicio', 'fim', 'produto'}:
            return Response({'message': 'Informe apenas pergunta e filtros permitidos.'}, status=400)
        pergunta = request.data.get('pergunta')
        if not isinstance(pergunta, str) or not pergunta.strip() or len(pergunta) > 300:
            return Response({'message': 'Informe uma pergunta de até 300 caracteres.'}, status=400)
        inicio, fim = request.data.get('inicio') or '', request.data.get('fim') or ''
        produto = request.data.get('produto') or ''
        if not isinstance(inicio, str) or not isinstance(fim, str) or not isinstance(produto, str):
            return Response({'message': 'Informe filtros válidos.'}, status=400)
        if produto and not re.fullmatch(r'[1-9][0-9]{0,9}', produto):
            return Response({'message': 'Informe um produto válido.'}, status=400)
        try:
            inicio_data = date.fromisoformat(inicio) if inicio else None
            fim_data = date.fromisoformat(fim) if fim else None
        except ValueError:
            return Response({'message': 'Informe datas válidas no formato AAAA-MM-DD.'}, status=400)
        if inicio_data and fim_data and inicio_data > fim_data:
            return Response({'message': 'A data inicial não pode ser posterior à final.'}, status=400)
        consulta = registros_empresa(empresa)
        if produto:
            consulta = consulta.filter(produto_id=int(produto))
        atual = consulta
        if inicio_data:
            atual = atual.filter(data__gte=inicio_data)
        if fim_data:
            atual = atual.filter(data__lte=fim_data)
        itens = SerializadorRegistro(atual, many=True, context={'empresa': empresa}).data
        intervalo = periodo_anterior(inicio_data, fim_data)
        anteriores = None
        if intervalo:
            anteriores = SerializadorRegistro(consulta.filter(data__gte=intervalo[0], data__lte=intervalo[1]), many=True, context={'empresa': empresa}).data
        analise = construir_analise(itens, anteriores, intervalo)
        resposta = analisar(empresa.pk, analise, inicio, fim, pergunta)
        return Response(resposta)


class Relatorio(VisaoAPIZenWaste):
    def get(self, request):
        empresa, erro = exigir_empresa(request)
        if erro:
            return erro
        inicio, fim = request.query_params.get('inicio', ''), request.query_params.get('fim', '')
        produto_filtro = request.query_params.get('produto', '').strip()
        if produto_filtro and not re.fullmatch(r'[1-9][0-9]{0,9}', produto_filtro):
            return Response({'message': 'Informe um produto válido.'}, status=400)
        try:
            inicio_data = date.fromisoformat(inicio) if inicio else None
            fim_data = date.fromisoformat(fim) if fim else None
        except ValueError:
            return Response({'message': 'Informe datas válidas no formato AAAA-MM-DD.'}, status=400)
        if inicio_data and fim_data and inicio_data > fim_data:
            return Response({'message': 'A data inicial não pode ser posterior à final.'}, status=400)
        registros = registros_empresa(empresa)
        if produto_filtro:
            registros = registros.filter(produto_id=int(produto_filtro))
        if inicio_data:
            registros = registros.filter(data__gte=inicio_data)
        if fim_data:
            registros = registros.filter(data__lte=fim_data)
        itens = SerializadorRegistro(registros, many=True, context={'empresa': empresa}).data
        intervalo_anterior = periodo_anterior(inicio_data, fim_data)
        itens_anteriores = None
        if intervalo_anterior:
            anteriores = registros_empresa(empresa).filter(data__gte=intervalo_anterior[0], data__lte=intervalo_anterior[1])
            if produto_filtro:
                anteriores = anteriores.filter(produto_id=int(produto_filtro))
            itens_anteriores = SerializadorRegistro(anteriores, many=True, context={'empresa': empresa}).data
        analise = construir_analise(itens, itens_anteriores, intervalo_anterior)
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
            'empresa': empresa.razao_social, 'inicio': inicio, 'fim': fim, 'analise': analise,
            'filtros_aplicados': {'produto': int(produto_filtro) if produto_filtro else None,
                                  'produto_aplicado_as_entregas': False},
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
