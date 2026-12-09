"""Capacidades comerciais por contrato; participação/posse segue no domínio.

As rotas ambientais e logísticas conservam suas próprias autorizações. Os nomes
de rota (resolvidos pelo Django) não são fornecidos pelo cliente.
"""


def permite_contrato_comercial(empresa, requisicao):
    rota = getattr(getattr(requisicao, "resolver_match", None), "url_name", "") or ""
    papeis = set(empresa.papeis.values_list("codigo", flat=True))
    if not papeis and not hasattr(empresa, "acesso_usuario"):
        # Compatibilidade explícita: contas anteriores sem papéis não são migradas
        # nem recebem novos privilégios persistidos nesta entrega.
        return True
    if rota.startswith("api-inventory-"):
        return bool(papeis & {"vendedora", "compradora"})
    if rota in {"api-marketplace-seller-ads", "api-marketplace-ad-finalize"} or (
        rota in {"api-marketplace-ads", "api-marketplace-ad-detail"} and requisicao.method not in {"GET", "HEAD", "OPTIONS"}
    ):
        return "vendedora" in papeis
    if rota == "api-orders" and requisicao.method == "POST":
        return "compradora" in papeis
    return True
