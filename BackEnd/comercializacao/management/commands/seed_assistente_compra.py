"""Ofertas fictícias para experimentar a busca por linguagem natural localmente."""
from decimal import Decimal

from django.conf import settings
from django.contrib.auth.hashers import make_password
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from anuncios.models import Anuncio
from comercializacao.serializers import SerializadorEntradaAnuncio
from comercializacao.servicos import criar_anuncio
from empresas.models import Empresa, PapelEmpresa
from empresas.servicos import atribuir_papeis_empresa


OFERTAS = (
    ('Plástico PEAD em aparas', 'Plástico', '1200', 'kg', '2.80', 'Campinas - SP'),
    ('Plástico PP moído', 'Plástico', '800', 'kg', '3.20', 'Sumaré - SP'),
    ('Plástico PEAD em lote de toneladas', 'Plástico', '1.500', 't', '3000.00', 'Limeira - SP'),
    ('Plástico PEAD em lote pequeno', 'Plástico', '200', 'kg', '2.20', 'Campinas - SP'),
    ('Plástico PET em flocos', 'Plástico', '1000', 'kg', '4.50', 'Piracicaba - SP'),
    ('Aparas de papelão', 'Papel', '1500', 'kg', '0.65', 'Americana - SP'),
    ('Sucata de alumínio', 'Metal', '600', 'kg', '8.50', 'Campinas - SP'),
    ('Cacos de vidro', 'Vidro', '2000', 'kg', '0.40', 'Rio Claro - SP'),
)
EMAIL_DEMO = 'vendedor.assistente@zenwaste.example'
NOME_EMPRESA = 'ZenWaste Demonstração - Materiais de Teste'


class Command(BaseCommand):
    help = 'Cria oito anúncios fictícios para testar o assistente (somente DEBUG, sem duplicar ofertas).'

    @transaction.atomic
    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError('Este comando de demonstração exige DEBUG=True.')

        empresa, criada = Empresa.objects.get_or_create(
            email=EMAIL_DEMO,
            defaults={
                'razao_social': NOME_EMPRESA,
                'cnpj': '99999999000191',
                'telefone_whatsapp': '00000000000',
                'descricao_segmento': 'Dados fictícios para testes do assistente',
                # Sem credenciais de acesso e sem contato de uma empresa real.
                'senha': make_password(None),
            },
        )
        if empresa.razao_social != NOME_EMPRESA or not empresa.ativo:
            raise CommandError('O identificador de demonstração já pertence a outra empresa ou está inativo.')
        if criada:
            atribuir_papeis_empresa(empresa, [PapelEmpresa.Codigo.VENDEDORA])

        criados = 0
        for nome, tipo, quantidade, unidade, preco, cidade in OFERTAS:
            titulo = f'[Teste IA] {nome}'
            if Anuncio.objects.filter(produto__empresa=empresa, produto__nome_residuo=titulo).exists():
                continue
            entrada = SerializadorEntradaAnuncio(data={
                'name': titulo,
                'type': tipo,
                'quantity': Decimal(quantidade),
                'unit': unidade,
                'price': Decimal(preco),
                'location': cidade,
                'description': (
                    'Anúncio fictício para testar o assistente de compra. '
                    'Sem oferta comercial real. Composição, aplicação e frete sujeitos a confirmação no teste.'
                ),
            })
            entrada.is_valid(raise_exception=True)
            anuncio = criar_anuncio(empresa, entrada.validated_data)
            criados += 1
            self.stdout.write(f'#{anuncio.pk}: {titulo} | {quantidade} {unidade} | R$ {preco}/{unidade}')

        self.stdout.write(self.style.SUCCESS(
            f'{criados} anúncios criados; {len(OFERTAS) - criados} já existentes preservados.'
        ))
