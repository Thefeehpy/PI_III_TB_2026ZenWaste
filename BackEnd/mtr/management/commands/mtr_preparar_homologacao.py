"""Inspeção consultiva no Django já configurado. Não cria empresa, poderes ou concessão."""
import json
from uuid import UUID
from django.core.management.base import BaseCommand,CommandError
from django.db import connection
from mtr.aprovacao_homologacao import aprovacao_vigente
from mtr.models import OperadorMTR, RascunhoMTR
from mtr.servicos_mvp import ErroMTR
from mtr.sigor.preparacao import carregar_metadata_runtime,inspecionar,exigir_ambiente_mtr05


class Command(BaseCommand):
    help='Inspeciona cadastro/unidade API10 sem carregar senha, token ou chave e sem escrita.'
    def add_arguments(self,parser):
        parser.add_argument('--email',required=True)
        parser.add_argument('--usuario',default=None)
        parser.add_argument('--rascunho',type=UUID)
    def handle(self,*args,**options):
        if connection.vendor!='postgresql':raise CommandError('PostgreSQL isolado exigido.')
        banco,porta,system_id=exigir_ambiente_mtr05()
        carregar_metadata_runtime()
        result=inspecionar(options['email'],options['usuario']);result['database']=banco;result['porta']=porta;result['system_id']=system_id
        if options['rascunho']:
            rascunho=RascunhoMTR.objects.filter(pk=options['rascunho'],empresa_id=result['empresa_id'],excluido_em__isnull=True).first()
            operador=OperadorMTR.objects.select_related('usuario').filter(pk=result['vinculo_operador_id']).first()
            try:
                aprovacao=aprovacao_vigente(rascunho,operador,'pode_revisar') if rascunho and operador else None
            except ErroMTR as erro:
                if erro.detail['codigo']!='APROVACAO_OPERADOR_NECESSARIA':
                    raise
                aprovacao=None
            result['aprovacao_preparo_vigente']=str(aprovacao.pk) if aprovacao else None
        self.stdout.write(json.dumps(result,ensure_ascii=False))
