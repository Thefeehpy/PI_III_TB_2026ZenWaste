from decimal import Decimal
import re

from rest_framework import serializers
from pedidos.coleta import hoje_coleta


def validar_data_coleta(valor):
    if valor < hoje_coleta():
        raise serializers.ValidationError("Escolha hoje ou uma data futura para a coleta.")
    return valor


class SerializadorCriacaoPedido(serializers.Serializer):
    listingId = serializers.IntegerField(min_value=1)
    quantity = serializers.DecimalField(
        max_digits=12,
        decimal_places=3,
        min_value=Decimal("0.001"),
    )
    buyer = serializers.DictField()
    fulfillment = serializers.ChoiceField(choices=("pickup", "quote"), required=False)
    destination = serializers.CharField(max_length=255, required=False)
    freightBudget = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal("0.01"), required=False)
    carrierIds = serializers.ListField(child=serializers.IntegerField(min_value=1), min_length=1, max_length=50, required=False)
    pickupDate = serializers.DateField(required=False, validators=[validar_data_coleta])

    def validate(self, dados):
        if dados.get("fulfillment", "pickup") != "quote" and ("freightBudget" in dados or "carrierIds" in dados):
            raise serializers.ValidationError("Valor sugerido e transportadoras se aplicam somente à cotação de frete.")
        if "carrierIds" in dados:
            if len(set(dados["carrierIds"])) != len(dados["carrierIds"]):
                raise serializers.ValidationError({"carrierIds": "Selecione cada transportadora uma única vez."})
            dados["carrierIds"] = sorted(dados["carrierIds"])
        if dados.get("fulfillment") == "quote" and not dados.get("destination", "").strip():
            raise serializers.ValidationError({"destination": "Informe o endereço completo de entrega."})
        if dados.get("fulfillment", "pickup") == "pickup" and not dados.get("pickupDate"):
            raise serializers.ValidationError({"pickupDate": "Informe o dia proposto para a coleta própria."})
        if dados.get("fulfillment") == "quote" and dados.get("pickupDate"):
            raise serializers.ValidationError({"pickupDate": "A data de coleta própria não se aplica à cotação de frete."})
        return dados
    def validate_buyer(self, valor):
        campos = ("name", "email", "document", "phone")
        if any(not isinstance(valor.get(campo), str) for campo in campos):
            raise serializers.ValidationError("Informe todos os dados do comprador.")

        compradora = {campo: valor[campo].strip() for campo in campos}
        if not compradora["name"] or len(compradora["name"]) > 120:
            raise serializers.ValidationError({"name": "Informe o nome do comprador."})
        if not compradora["email"] or len(compradora["email"]) > 256 or "@" not in compradora["email"]:
            raise serializers.ValidationError({"email": "Informe um e-mail valido."})

        documento = re.sub(r"\D", "", compradora["document"])
        if len(documento) != 14:
            raise serializers.ValidationError({"document": "Informe um CNPJ valido."})
        compradora["document"] = documento
        compradora["phone"] = re.sub(r"\D", "", compradora["phone"])
        if len(compradora["phone"]) < 10 or len(compradora["phone"]) > 13:
            raise serializers.ValidationError({"phone": "Informe um telefone valido."})
        return compradora


class SerializadorPropostaColeta(serializers.Serializer):
    date = serializers.DateField(validators=[validar_data_coleta])
    version = serializers.IntegerField(min_value=1)


class SerializadorDecisaoColeta(serializers.Serializer):
    approve = serializers.BooleanField()
    version = serializers.IntegerField(min_value=1)
    reason = serializers.CharField(max_length=500, required=False, allow_blank=True)

    def validate(self, dados):
        if not dados["approve"] and not dados.get("reason", "").strip():
            raise serializers.ValidationError({"reason": "Informe o motivo para a compradora propor outro dia."})
        return dados


class SerializadorPagamentoCartao(serializers.Serializer):
    method = serializers.ChoiceField(choices=("credit", "debit"))
    token = serializers.CharField(max_length=512, trim_whitespace=True)
    brand = serializers.CharField(max_length=32, required=False, allow_blank=True)
    last4 = serializers.RegexField(r"^\d{4}$", required=False, allow_blank=True)
    installments = serializers.IntegerField(min_value=1, max_value=12, default=1)

    def to_internal_value(self, dados):
        campos_permitidos = {"method", "token", "brand", "last4", "installments"}
        campos_desconhecidos = set(dados) - campos_permitidos
        if campos_desconhecidos:
            raise serializers.ValidationError({
                "message": "Envie somente o token do provedor; dados brutos do cartao nao sao aceitos."
            })
        return super().to_internal_value(dados)

    def validate(self, atributos):
        if atributos["method"] == "debit" and atributos["installments"] != 1:
            raise serializers.ValidationError({"installments": "Debito aceita apenas pagamento a vista."})
        return atributos


class SerializadorPagamentoPix(serializers.Serializer):
    pass


class SerializadorResultadoSimulado(serializers.Serializer):
    result = serializers.ChoiceField(choices=("paid", "failed"))
