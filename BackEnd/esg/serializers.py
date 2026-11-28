from decimal import Decimal, localcontext
from rest_framework import serializers
from produtos.models import Produto
from .models import RegistroReaproveitamento


class SerializadorRegistro(serializers.ModelSerializer):
    produto_nome = serializers.CharField(source='produto.nome_residuo', read_only=True)
    categoria = serializers.CharField(source='produto.categoria.nome_material', read_only=True)
    co2_evitado_kg = serializers.SerializerMethodField()
    co2_transporte_kg = serializers.SerializerMethodField()

    class Meta:
        model = RegistroReaproveitamento
        fields = ['id', 'produto', 'produto_nome', 'categoria', 'data', 'quantidade_kg', 'destino', 'referencia',
                  'fator_evitado', 'fonte_evitado', 'distancia_km', 'fator_transporte', 'fonte_transporte',
                  'co2_evitado_kg', 'co2_transporte_kg', 'criado_em', 'atualizado_em']
        read_only_fields = ['id', 'criado_em', 'atualizado_em']

    def get_fields(self):
        fields = super().get_fields()
        fields['produto'].queryset = Produto.objects.filter(empresa=self.context['empresa'])
        return fields

    def validate_quantidade_kg(self, value):
        if value <= 0:
            raise serializers.ValidationError('A quantidade deve ser maior que zero.')
        return value

    def validate(self, attrs):
        def valor(nome, default=None):
            return attrs.get(nome, getattr(self.instance, nome, default))

        fator = valor('fator_evitado')
        fonte = (valor('fonte_evitado', '') or '').strip()
        distancia = valor('distancia_km')
        fator_transporte = valor('fator_transporte')
        fonte_transporte = (valor('fonte_transporte', '') or '').strip()
        erros = {}
        for nome in ('fator_evitado', 'distancia_km', 'fator_transporte'):
            numero = valor(nome)
            if numero is not None and numero < 0:
                erros[nome] = 'Informe um valor igual ou maior que zero.'
        if (fator is None) != (not fonte):
            erros['fonte_evitado'] = 'Informe o fator e sua fonte juntos, ou deixe ambos em branco.'
        informados = [distancia is not None, fator_transporte is not None, bool(fonte_transporte)]
        if any(informados) and not all(informados):
            erros['fonte_transporte'] = 'Informe distância, fator de transporte e fonte juntos, ou deixe os três em branco.'
        if erros:
            raise serializers.ValidationError(erros)
        return attrs

    def get_co2_evitado_kg(self, obj):
        if obj.fator_evitado is None:
            return None
        with localcontext() as contexto:
            contexto.prec = 50
            return format(obj.quantidade_kg * obj.fator_evitado, 'f')

    def get_co2_transporte_kg(self, obj):
        if obj.distancia_km is None or obj.fator_transporte is None:
            return None
        with localcontext() as contexto:
            contexto.prec = 50
            return format(obj.quantidade_kg / Decimal('1000') * obj.distancia_km * obj.fator_transporte, 'f')
