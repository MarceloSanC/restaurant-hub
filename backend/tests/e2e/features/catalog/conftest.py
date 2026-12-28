"""O cenário de staff (restaurante, duas unidades, dono e gerente) reusado por catalog."""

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
