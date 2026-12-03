"""Endereços e bancos permitidos nos ensaios locais com o provedor MOCK."""

from dataclasses import dataclass


@dataclass(frozen=True)
class PerfilEnsaio:
    porta_pg: int
    usuario_pg: str
    banco: str
    banco_testes: str
    porta_django: int
    porta_web: int

    @property
    def endereco_pg(self):
        return {"host": "127.0.0.1", "port": str(self.porta_pg), "user": self.usuario_pg}

    @property
    def bancos_permitidos(self):
        return {"postgres", self.banco, self.banco_testes}


PERFIS = {
    "fin04": PerfilEnsaio(55479, "fin04_api_owner", "fin04_checkout", "test_zenwaste_fretes_fin04", 8003, 8083),
    # Reusa a configuração offline de migrations da FIN-03 em outro cluster,
    # cuja identidade e diretório são conferidos antes de carregar o Django.
    "fin05": PerfilEnsaio(55477, "fin03_owner", "fin03_migracao", "test_zenwaste_fretes_fin03", 8005, 8085),
}
