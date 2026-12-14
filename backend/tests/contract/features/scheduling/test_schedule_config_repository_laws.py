"""Leis L-CF1…L-CF3 do `ScheduleConfigRepository` (concept 4.3 §4; ADR 4.8.0001)."""

import dataclasses
from datetime import time

import pytest

from restaurant_hub.features.scheduling.application.errors import (
    SchedulingSettingsVersionConflictError,
)
from restaurant_hub.features.scheduling.application.ports.out.schedule_config_repository import (
    ScheduleConfigRepository,
    SchedulingSettings,
    VersionedSchedulingSettings,
)
from restaurant_hub.features.scheduling.domain.value_objects.identifiers import TenantId
from restaurant_hub.features.scheduling.domain.value_objects.operational_calendar import (
    DayCutoff,
    OperationalCalendar,
    Weekday,
)
from restaurant_hub.features.scheduling.domain.value_objects.validation_config import (
    EnforcementMode,
    PolicyRule,
    ValidationConfig,
)
from tests.contract.features.scheduling.conftest import T1, T2

pytestmark = pytest.mark.contract


def test_l_cf1_devolve_a_configuracao_gravada_do_tenant(
    config_world: tuple[ScheduleConfigRepository, SchedulingSettings],
) -> None:
    repo, gravada = config_world
    assert repo.find_settings(T1) == gravada


def test_l_cf1_tenant_sem_configuracao_devolve_none_e_nunca_a_de_outro(
    config_world: tuple[ScheduleConfigRepository, SchedulingSettings],
) -> None:
    repo, _ = config_world
    assert repo.find_settings(T2) is None


# --- L-CF2 e L-CF3 (Stage 4.8, ADR 4.8.0001) -------------------------------------------------

_OUTRA = SchedulingSettings(
    calendar=OperationalCalendar(week_start=Weekday.THURSDAY, day_cutoff=DayCutoff(at=time(6, 30))),
    validation=dataclasses.replace(
        ValidationConfig.default(),
        overlap=PolicyRule(enabled=False, mode=EnforcementMode.WARN),
        min_rest_minutes=600,
    ),
    notify_on_publish=True,
)


def test_l_cf2_a_versionada_e_a_mesma_configuracao_na_versao_1(
    config_world: tuple[ScheduleConfigRepository, SchedulingSettings],
) -> None:
    repo, gravada = config_world
    assert repo.find_versioned_settings(T1) == VersionedSchedulingSettings(gravada, 1)
    assert repo.find_versioned_settings(T2) is None


def test_l_cf3_primeira_gravacao_sobre_a_versao_0_nasce_na_1(
    config_world: tuple[ScheduleConfigRepository, SchedulingSettings],
) -> None:
    repo, gravada = config_world
    assert repo.save_settings(T2, _OUTRA, expected_version=0) == 1
    assert repo.find_versioned_settings(T2) == VersionedSchedulingSettings(_OUTRA, 1)
    assert repo.find_settings(T2) == _OUTRA
    # O outro tenant não foi tocado.
    assert repo.find_versioned_settings(T1) == VersionedSchedulingSettings(gravada, 1)


def test_l_cf3_gravacao_sobre_a_versao_vigente_sobe_uma(
    config_world: tuple[ScheduleConfigRepository, SchedulingSettings],
) -> None:
    repo, _ = config_world
    assert repo.save_settings(T1, _OUTRA, expected_version=1) == 2  # noqa: PLR2004
    assert repo.save_settings(T1, _OUTRA, expected_version=2) == 3  # noqa: PLR2004
    assert repo.find_versioned_settings(T1) == VersionedSchedulingSettings(_OUTRA, 3)
    assert repo.find_settings(T2) is None


@pytest.mark.parametrize(
    ("tenant", "esperada", "atual"),
    [
        (T1, 0, 1),  # já gravada, o editor achou que não
        (T1, 2, 1),  # versão do futuro
        (T2, 1, 0),  # nunca gravada, o editor achou que sim
    ],
)
def test_l_cf3_versao_que_nao_e_a_gravada_recusa_sem_gravar(
    config_world: tuple[ScheduleConfigRepository, SchedulingSettings],
    tenant: TenantId,
    esperada: int,
    atual: int,
) -> None:
    repo, gravada = config_world
    with pytest.raises(SchedulingSettingsVersionConflictError) as excinfo:
        repo.save_settings(tenant, _OUTRA, expected_version=esperada)
    assert (excinfo.value.expected_version, excinfo.value.current_version) == (esperada, atual)
    assert repo.find_versioned_settings(T1) == VersionedSchedulingSettings(gravada, 1)
    assert repo.find_settings(T2) is None
