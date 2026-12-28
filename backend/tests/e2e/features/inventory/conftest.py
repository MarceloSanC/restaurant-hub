"""Fixtures dos e2e de inventory: o cenário de staff, pela API, contra o Postgres."""

from tests.e2e.features.staff.conftest import (
    admin_semeado,
    app_e2e,
    caixa_de_entrada,
    cenario,
    client,
    settings_e2e,
)

__all__ = [
    "admin_semeado",
    "app_e2e",
    "caixa_de_entrada",
    "cenario",
    "client",
    "settings_e2e",
]
