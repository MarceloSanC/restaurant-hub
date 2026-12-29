"""O fuso da unidade, lido pela fachada de identity."""

from typing import cast
from zoneinfo import ZoneInfo

import pytest

from restaurant_hub.features.identity.application.facade import IdentityUnitFacade
from restaurant_hub.features.pos.adapters.out.identity.local_unit_timezone_reader import (
    LocalUnitTimezoneReader,
)
from tests.contract.features.pos.support import T1, U1, U2

pytestmark = pytest.mark.unit


class _Units:
    def __init__(self, **zones: str) -> None:
        self._zones = zones

    def timezone(self, *, tenant_id: str, unit_id: str) -> str | None:
        assert tenant_id == T1
        return self._zones.get(unit_id)


def _reader(**zones: str) -> LocalUnitTimezoneReader:
    return LocalUnitTimezoneReader(cast(IdentityUnitFacade, _Units(**zones)))


def test_a_chave_iana_vira_o_fuso() -> None:
    assert _reader(u1="America/Manaus").timezone_of(T1, U1) == ZoneInfo("America/Manaus")


def test_unidade_sem_fuso_ou_chave_desconhecida_e_defeito() -> None:
    for unit in (U1, U2):
        with pytest.raises(LookupError):
            _reader(u1="Marte/Olympus").timezone_of(T1, unit)
