"""Autorização por participação real no frete, sem depender de JWT ou DRF."""

from app.excecoes import ErroRegraNegocio
from empresas.models import PapelEmpresa


def oportunidade_publica_para(empresa, frete):
    from django.utils import timezone
    t = getattr(frete, "contratacao_pedido", None)
    return bool(empresa and empresa.ativo and t and t.cotacao_publica and t.situacao == "cotando"
        and frete.situacao == "em_cotacao" and frete.modalidade == "cotar"
        and t.cotacoes_expiram_em > timezone.now() and t.pedido.reserva_expira_em > timezone.now()
        and t.pedido.situacao in ("awaiting_payment", "failed") and not t.pedido.cancelamento_solicitado
        and empresa.pk not in (frete.empresa_vendedora_id, frete.empresa_compradora_id)
        and empresa.papeis.filter(codigo=PapelEmpresa.Codigo.TRANSPORTADORA).exists())


class ErroAcessoFrete(ErroRegraNegocio):
    codigo_http = 403


class ErroFreteNaoEncontrado(ErroRegraNegocio):
    codigo_http = 404


def permissoes_frete(empresa, frete):
    ativa = bool(empresa and empresa.ativo)
    t = getattr(frete, "contratacao_pedido", None) if not frete._state.adding else None
    retirada_liberada = True
    if t:
        from mtr.pedido import status_mtr
        retirada_liberada = t.situacao == "contratado" and status_mtr(frete)["documentAvailable"]
    return {
        "gerenciar": ativa and frete.empresa_vendedora_id == empresa.pk,
        "registrar_retirada": ativa and frete.empresa_vendedora_id == empresa.pk and frete.pode_registrar_retirada and retirada_liberada,
        "confirmar_entrega": ativa and frete.empresa_compradora_id == empresa.pk and frete.pode_confirmar_entrega and (not t or bool(t.entrega_informada_em)),
        "contratar": ativa and empresa.pk == (frete.empresa_compradora_id if t else frete.empresa_vendedora_id),
    }


def exigir_gestao_frete(empresa, frete):
    if not permissoes_frete(empresa, frete)["gerenciar"]:
        raise ErroAcessoFrete("Somente a empresa vendedora pode gerenciar este frete.")


def exigir_confirmacao_entrega(empresa, frete):
    if not empresa or not empresa.ativo or frete.empresa_compradora_id != empresa.pk:
        raise ErroAcessoFrete("Somente a empresa compradora pode confirmar o recebimento.")


def exigir_transportadora(empresa):
    if not empresa or not empresa.ativo or not empresa.papeis.filter(codigo=PapelEmpresa.Codigo.TRANSPORTADORA).exists():
        raise ErroAcessoFrete("Esta operação exige uma empresa ativa com o papel de transportadora.")


def exigir_envio_cotacao(empresa, frete):
    exigir_transportadora(empresa)
    if not frete.convites.filter(transportadora=empresa).exists() and not oportunidade_publica_para(empresa, frete):
        raise ErroAcessoFrete("A transportadora precisa de um convite para enviar sua cotação.")
