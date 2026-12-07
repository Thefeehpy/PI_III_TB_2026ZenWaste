from rest_framework import serializers
from empresas.serializers import SerializadorEmpresa
from empresas.servicos import cadastrar_empresa


class SerializadorPerfilCadastro(serializers.Serializer):
    perfil = serializers.ChoiceField(choices=["empresa", "transportadora"], default="empresa")


class SerializadorCadastroTransportadora(SerializadorEmpresa):
    def create(self, dados_validados):
        # O cadastro público escolhe apenas um perfil comercial conhecido.
        # Nunca recebe uma lista arbitrária de papéis/permissões do navegador.
        return cadastrar_empresa(dados_validados, codigos_papeis=["transportadora"])


class SerializadorAcesso(serializers.Serializer):
    email = serializers.EmailField()
    # Campo mantido em ingles para preservar o contrato JSON de acesso.
    password = serializers.CharField(write_only=True, trim_whitespace=False)


class SerializadorRecuperacaoSenha(serializers.Serializer):
    email = serializers.EmailField()
