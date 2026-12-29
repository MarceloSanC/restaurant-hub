"""O fuso da unidade lido de identity, e as formas de não haver um: o corte do dia de venda."""

from zoneinfo import ZoneInfo

import pytest

from restaurant_hub.features.inventory.adapters.out.identity.local_unit_timezone_reader import (
    LocalUnitTimezoneReader,
)
from restaurant_hub.features.inventory.application.errors import UnitTimezoneUnavailableError
from tests.unit.features.inventory.application.support import T1, U1

pytestmark = pytest.mark.unit


class _Units:
    """`IdentityUnitFacade` de mentira: guarda o pedido e devolve a chave pré-montada."""

    def __init__(self, key: str | None) -> None:
        self.key = key
        self.asked: list[tuple[str, str]] = []

    def timezone(self, *, tenant_id: str, unit_id: str) -> str | None:
        self.asked.append((tenant_id, unit_id))
        return self.key


def test_a_chave_de_identity_vira_o_fuso() -> None:
    units = _Units("America/Manaus")

    zone = LocalUnitTimezoneReader(units).timezone_of(T1, U1)  # type: ignore[arg-type]

    assert zone == ZoneInfo("America/Manaus")
    assert units.asked == [("t1", "u1")]


@pytest.mark.parametrize("key", [None, "", "Marte/Base", "../etc/passwd"])
def test_sem_chave_utilizavel_nao_ha_dia(key: str | None) -> None:
    with pytest.raises(UnitTimezoneUnavailableError):
        LocalUnitTimezoneReader(_Units(key)).timezone_of(T1, U1)  # type: ignore[arg-type]
