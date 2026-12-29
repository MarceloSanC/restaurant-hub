"""As fontes da configuração do servidor: o catálogo, a resolução e o segredo (ADR 7.4.0001)."""

import json
from typing import Any

import pytest
from pydantic import SecretStr, ValidationError

from restaurant_hub.features.timeclock.adapters.out.controlid.configured_sources import (
    ConfiguredSources,
)
from restaurant_hub.features.timeclock.adapters.out.controlid.rhid_client import (
    AfdRoute,
    RhidCredentials,
)
from restaurant_hub.features.timeclock.adapters.out.controlid.rhid_time_record_source import (
    RhidSourceConfig,
)
from restaurant_hub.features.timeclock.application.ports.out.clock_source_catalog import (
    ConfiguredClockSource,
)
from restaurant_hub.features.timeclock.application.ports.out.time_record_source import (
    ClockSourceRef,
)
from restaurant_hub.features.timeclock.domain.value_objects.identifiers import (
    ClockSourceId,
    TenantId,
    UnitId,
)
from restaurant_hub.shared.infrastructure.config.settings import Settings

pytestmark = pytest.mark.unit

_PASSWORD = "senha-do-operador"
_EMAIL = "operador@exemplo.test"
_KEY = "k" * 32
_CLOCK = {
    "tenant_id": "t1",
    "unit_id": "u1",
    "source_id": "clock-1",
    "name": "Entrada",
    "email": _EMAIL,
    "password": _PASSWORD,
    "equipment_id": 7,
}


def _settings(
    monkeypatch: pytest.MonkeyPatch, *sources: dict[str, Any], key: str = _KEY
) -> Settings:
    """`Settings` lido do ambiente, como no servidor."""
    monkeypatch.setenv("TIMECLOCK_SOURCES", json.dumps(sources))
    monkeypatch.setenv("TIMECLOCK_PERSON_KEY", _KEY)
    return Settings(_env_file=None)  # type: ignore[call-arg]


def _sources(monkeypatch: pytest.MonkeyPatch, *sources: dict[str, Any]) -> ConfiguredSources:
    return ConfiguredSources.from_declarations(_settings(monkeypatch, *sources).timeclock_sources)


def test_o_catalogo_e_por_unidade_e_nao_traz_credencial(monkeypatch: pytest.MonkeyPatch) -> None:
    sources = _sources(
        monkeypatch,
        _CLOCK,
        {**_CLOCK, "source_id": "clock-2", "name": "Cozinha", "equipment_id": 8},
        {**_CLOCK, "unit_id": "u2", "source_id": "clock-3", "equipment_id": 9},
        {**_CLOCK, "tenant_id": "t2"},
    )

    assert sources.list_unit_sources(TenantId("t1"), UnitId("u1")) == (
        ConfiguredClockSource(ClockSourceId("clock-1"), "Entrada"),
        ConfiguredClockSource(ClockSourceId("clock-2"), "Cozinha"),
    )
    assert sources.list_unit_sources(TenantId("t2"), UnitId("u2")) == ()


def test_resolve_so_a_fonte_daquele_restaurante(monkeypatch: pytest.MonkeyPatch) -> None:
    sources = _sources(
        monkeypatch,
        {**_CLOCK, "route": "collector", "clock_device_ids": [1, 2], "domain": "rede"},
    )

    assert sources.resolve(ClockSourceRef("t1", "clock-1", "UTC")) == RhidSourceConfig(
        RhidCredentials(_EMAIL, _PASSWORD, "rede"), 7, AfdRoute.COLLECTOR, frozenset({1, 2})
    )
    assert sources.resolve(ClockSourceRef("t2", "clock-1", "UTC")) is None
    assert sources.resolve(ClockSourceRef("t1", "clock-9", "UTC")) is None


@pytest.mark.parametrize(
    ("other", "message"),
    [
        ({"unit_id": "u2", "equipment_id": 8}, "repetida"),
        ({"unit_id": "u2", "source_id": "clock-2"}, "equipamento"),
    ],
)
def test_declaracao_incoerente_nao_sobe(
    monkeypatch: pytest.MonkeyPatch, other: dict[str, Any], message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        _sources(monkeypatch, _CLOCK, {**_CLOCK, **other})


@pytest.mark.parametrize(
    "broken",
    [
        {**_CLOCK, "equipment_id": 0},
        {**_CLOCK, "route": "outra"},
        {**_CLOCK, "senha": _PASSWORD},
        {**_CLOCK, "name": ""},
        {k: v for k, v in _CLOCK.items() if k != "tenant_id"},
    ],
)
def test_o_erro_de_configuracao_nao_mostra_o_segredo(
    monkeypatch: pytest.MonkeyPatch, broken: dict[str, Any]
) -> None:
    with pytest.raises(ValidationError) as excinfo:
        _settings(monkeypatch, broken)

    assert _PASSWORD not in str(excinfo.value)
    assert _EMAIL not in str(excinfo.value)


def test_a_configuracao_carregada_nao_mostra_o_segredo(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = _settings(monkeypatch, _CLOCK)
    config = ConfiguredSources.from_declarations(settings.timeclock_sources)
    shown = f"{settings!r} {config.resolve(ClockSourceRef('t1', 'clock-1', 'UTC'))!r}"

    assert not any(secret in shown for secret in (_PASSWORD, _EMAIL, _KEY))


def test_sem_relogio_a_app_sobe_sem_a_chave() -> None:
    settings = Settings(_env_file=None)  # type: ignore[call-arg]
    nothing = ConfiguredSources.from_declarations(settings.timeclock_sources)

    first, second = (nothing.person_key(settings.timeclock_person_key) for _ in range(2))

    assert len(first) == len(second) == 32  # noqa: PLR2004 — o mínimo do adapter
    assert first != second


def test_com_relogio_a_chave_e_obrigatoria(monkeypatch: pytest.MonkeyPatch) -> None:
    sources = _sources(monkeypatch, _CLOCK)

    assert sources.person_key(SecretStr(_KEY)) == _KEY.encode()
    with pytest.raises(ValueError, match="TIMECLOCK_PERSON_KEY"):
        sources.person_key(SecretStr(""))
