from rest_framework import serializers


class ContratoMTR(serializers.Serializer):
    def to_internal_value(self,data):
        if not isinstance(data,dict) or set(data)-set(self.fields):
            raise serializers.ValidationError({'message':'Há campos não permitidos neste contrato.'})
        return super().to_internal_value(data)


class CriacaoRascunhoMTR(ContratoMTR):
    frete_id=serializers.UUIDField(required=False)
    tipo=serializers.ChoiceField(choices=['HOMOLOGACAO_INDEPENDENTE'],required=False)
    cenario=serializers.ChoiceField(choices=['MTR05B_HOMOLOGACAO'],required=False)
    finalidade=serializers.ChoiceField(choices=['SIMULACAO_LOCAL','ENVIO_SIGOR_HML'],required=False)
    unidade_geradora=serializers.IntegerField(min_value=1,max_value=2147483647,required=False)
    def validate(self,attrs):
        if ('frete_id' in attrs)==('tipo' in attrs):
            raise serializers.ValidationError('Selecione um frete existente ou o cenário independente de homologação.')
        if 'cenario' in attrs and attrs.get('tipo')!='HOMOLOGACAO_INDEPENDENTE':
            raise serializers.ValidationError('Cenário proposto disponível somente na preparação independente.')
        if 'finalidade' in attrs and (attrs.get('tipo')!='HOMOLOGACAO_INDEPENDENTE' or 'cenario' in attrs):
            raise serializers.ValidationError('Finalidade explícita disponível somente para um novo rascunho independente, sem cenário assistido.')
        if 'unidade_geradora' in attrs and (attrs.get('tipo')!='HOMOLOGACAO_INDEPENDENTE' or 'cenario' in attrs or attrs.get('finalidade', 'ENVIO_SIGOR_HML')!='ENVIO_SIGOR_HML'):
            raise serializers.ValidationError('Seleção de unidade disponível somente na preparação independente para envio HML.')
        return attrs


class AlteracaoRascunhoMTR(ContratoMTR):
    versao=serializers.IntegerField(min_value=1)
    dados=serializers.JSONField()


class RevisaoRascunhoMTR(ContratoMTR):
    versao=serializers.IntegerField(min_value=1)
    confirmacoes=serializers.JSONField()


class PreparacaoMTR(ContratoMTR):
    versao=serializers.IntegerField(min_value=1)
    cenario=serializers.ChoiceField(choices=['sucesso','rejeicao','timeout'],default='sucesso')
    confirmar_mock=serializers.BooleanField()


class DeclaracaoResponsavelMTR(ContratoMTR):
    nome=serializers.CharField(max_length=150,trim_whitespace=True)
    matricula=serializers.RegexField(r'^[\w./-]+$',max_length=50,trim_whitespace=True)

    def validate_nome(self,value):
        if any(ord(c)<32 for c in value) or len(value)<2:
            raise serializers.ValidationError('Informe o nome do responsável.')
        return ' '.join(value.split())


class SessaoOperadorMTR(ContratoMTR):
    usuario=serializers.CharField(max_length=150,trim_whitespace=True)
    senha=serializers.CharField(max_length=1024,trim_whitespace=False,write_only=True)


class ComandoVazioMTR(ContratoMTR):
    pass


class ExclusaoRascunhoMTR(ContratoMTR):
    versao = serializers.IntegerField(min_value=1)


class ConsultaPainelMTR(serializers.Serializer):
    secao = serializers.ChoiceField(choices=["cargas", "rascunhos", "historico"], default="cargas")
    pagina = serializers.IntegerField(min_value=1, default=1)
    tamanho_pagina = serializers.IntegerField(min_value=1, max_value=50, default=10)
    busca = serializers.CharField(max_length=100, required=False, allow_blank=True)
    operacao = serializers.ChoiceField(choices=["independente", "frete"], required=False)
    situacao = serializers.ChoiceField(choices=["pagamento", "emissao", "rascunho", "confirmada", "indeterminada",
                                                "rejeitada", "preparada"], required=False)
    de = serializers.DateField(required=False)
    ate = serializers.DateField(required=False)

    def validate(self, dados):
        if dados.get("de") and dados.get("ate") and dados["de"] > dados["ate"]:
            raise serializers.ValidationError({"ate": "Informe uma data final igual ou posterior à inicial."})
        return dados


class AlteracaoOperacionalMTR(ContratoMTR):
    versao=serializers.IntegerField(min_value=1)
    dados=serializers.DictField(child=serializers.CharField(allow_blank=True,allow_null=True,max_length=1000))
    contexto=serializers.JSONField()


class PreparacaoOperacionalMTR(ContratoMTR):
    versao=serializers.IntegerField(min_value=1)
    modo=serializers.ChoiceField(choices=['SIMULACAO','HOMOLOGACAO'])
    confirmar_preparacao=serializers.BooleanField()
