"""Cadastro público integrado; papéis derivam somente do tipo permitido."""
import re
import uuid

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Value
from django.db.models.functions import Replace
from localflavor.br.forms import BRCNPJField
from rest_framework import serializers

from empresas.models import Empresa, PapelEmpresa, VinculoUsuarioEmpresa
from empresas.servicos import cadastrar_empresa


class CadastroPublico(serializers.Serializer):
    razaoSocial = serializers.CharField(max_length=100)
    cnpj = serializers.CharField(max_length=18)
    segmento = serializers.CharField(max_length=60, required=False, allow_blank=True, default="")
    email = serializers.EmailField(max_length=254)
    telefone = serializers.CharField(max_length=20)
    password = serializers.CharField(write_only=True, trim_whitespace=False, min_length=8, max_length=128)
    confirmPassword = serializers.CharField(write_only=True, required=False, trim_whitespace=False)
    tipoCadastro = serializers.ChoiceField(choices=("empresa", "transportadora"), default="empresa")

    def to_internal_value(self, data):
        if not isinstance(data, dict):
            raise serializers.ValidationError({"message": "Informe os campos do cadastro."})
        # Compatibilidade com o formulário já publicado em 4118e54. Não há
        # segundo campo persistido nem outro caminho para atribuir capacidades.
        if "perfil" in data:
            if "tipoCadastro" in data:
                raise serializers.ValidationError({
                    "tipoCadastro": "Envie somente tipoCadastro. O nome perfil pertence ao contrato anterior.",
                })
            data = data.copy()
            data["tipoCadastro"] = data.pop("perfil")
        desconhecidos = set(data) - set(self.fields)
        if desconhecidos:
            raise serializers.ValidationError({"message": "O cadastro contém campos não permitidos."})
        return super().to_internal_value(data)

    def validate_cnpj(self, value):
        try:
            normalizado = re.sub(r"\D", "", BRCNPJField().clean(value))
        except ValidationError as error:
            raise serializers.ValidationError("Informe um CNPJ válido.") from error
        # Contempla registros legados armazenados com máscara, sem reescrevê-los.
        consulta = Empresa.objects.annotate(cnpj_normalizado=Replace(Replace(Replace(
            "cnpj", Value("."), Value("")), Value("/"), Value("")), Value("-"), Value("")))
        if consulta.filter(cnpj_normalizado=normalizado).exists():
            raise serializers.ValidationError("Este CNPJ já está cadastrado.")
        return normalizado

    def validate_email(self, value):
        value = value.strip().lower()
        if Empresa.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError("Este e-mail não está disponível.")
        return value

    def validate_telefone(self, value):
        value = re.sub(r"[\s()+-]", "", value)
        if not re.fullmatch(r"\d{10,11}", value):
            raise serializers.ValidationError("Informe um telefone com DDD.")
        if Empresa.objects.filter(telefone_whatsapp=value).exists():
            raise serializers.ValidationError("Este telefone já está cadastrado.")
        return value

    def validate(self, data):
        if "confirmPassword" in data and data["confirmPassword"] != data["password"]:
            raise serializers.ValidationError({"confirmPassword": "As senhas não coincidem."})
        try:
            validate_password(data["password"], get_user_model()(email=data["email"]))
        except ValidationError as error:
            raise serializers.ValidationError({"password": error.messages}) from error
        return data

    def create(self, data):
        try:
            with transaction.atomic():
                # Username técnico evita colisões e não atribui identidade pessoal.
                user = get_user_model().objects.create_user(
                    username="empresa_" + uuid.uuid4().hex, email=data["email"],
                    password=data["password"], is_staff=False, is_superuser=False,
                )
                roles = (PapelEmpresa.Codigo.TRANSPORTADORA,) if data["tipoCadastro"] == "transportadora" else (
                    PapelEmpresa.Codigo.VENDEDORA, PapelEmpresa.Codigo.COMPRADORA,
                )
                empresa = cadastrar_empresa({
                    "razao_social": data["razaoSocial"], "cnpj": data["cnpj"],
                    "descricao_segmento": data["segmento"], "email": data["email"],
                    "telefone_whatsapp": data["telefone"], "senha": data["password"],
                }, codigos_papeis=roles)
                VinculoUsuarioEmpresa.objects.create(empresa=empresa, usuario=user)
                # Contas novas não possuem uma segunda credencial legada utilizável.
                # O marcador Django impede fallback após remoção indevida do vínculo.
                empresa.senha = "!"
                empresa.save(update_fields=["senha"])
                return empresa
        except IntegrityError as error:
            raise serializers.ValidationError({
                "message": "Cadastro não concluído: CNPJ, e-mail ou telefone já cadastrado. Confira os dados antes de tentar novamente.",
            }) from error
