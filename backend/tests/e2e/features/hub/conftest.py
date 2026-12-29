"""Fixtures dos e2e do hub: as do ponto, que já trazem escala, equipe e relógio na unidade A."""

from tests.e2e.features.timeclock.conftest import (
    admin_semeado,
    app_e2e,
    caixa_de_entrada,
    cenario,
    client,
    ponto,
    rhid,
    settings_e2e,
)

__all__ = [
    "admin_semeado",
    "app_e2e",
    "caixa_de_entrada",
    "cenario",
    "client",
    "ponto",
    "rhid",
    "settings_e2e",
]
