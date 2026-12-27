"""`PostgresScheduleConfigRepository` contra o Postgres — leitura (CA13) e gravação (4.8).

A suíte de lei (L-CF1) roda sobre a configuração **default**; aqui a linha é não-default em
todo campo, e gravada por `INSERT` direto, para que coluna trocada entre mapper e tabela não
passe: cada política difere das vizinhas, e os quatro limites são distintos dois a dois.
"""

import threading
from datetime import time
from typing import Any

import pytest
from sqlalchemy import Engine

from restaurant_hub.features.scheduling.adapters.out.postgres.schedule_config_repository import (
    PostgresScheduleConfigRepository,
)
from restaurant_hub.features.scheduling.adapters.out.postgres.tables import (
    POLICY_FIELDS,
    scheduling_settings,
)
from restaurant_hub.features.scheduling.application.errors import (
    SchedulingSettingsVersionConflictError,
)
from restaurant_hub.features.scheduling.application.ports.out.schedule_config_repository import (
    SchedulingSettings,
    VersionedSchedulingSettings,
)
from restaurant_hub.features.scheduling.domain.exceptions.errors import InvalidDayCutoffError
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
    WorkloadDirection,
)

pytestmark = [pytest.mark.integration]

# Habilitação e modo alternados por posição: vizinhas sempre diferem em ao menos um.
_REGRAS = {
    policy: PolicyRule(
        enabled=index % 2 == 0,
        mode=EnforcementMode.BLOCK if index % 3 == 0 else EnforcementMode.WARN,
    )
    for index, policy in enumerate(POLICY_FIELDS)
}


def _linha(tenant_id: str, **alteracao: object) -> dict[str, Any]:
    linha: dict[str, Any] = {
        "tenant_id": tenant_id,
        "week_start": "thursday",
        "day_cutoff": time(6, 15),
        "min_rest_minutes": 601,
        "daily_cap_minutes": 602,
        "weekly_cap_minutes": 2603,
        "workload_tolerance_minutes": 4,
        "workload_direction": "both",
        "notify_on_publish": True,
        "version": 1,
    }
    for policy, regra in _REGRAS.items():
        linha[f"{policy}_enabled"] = regra.enabled
        linha[f"{policy}_mode"] = regra.mode.value
    return {**linha, **alteracao}


def _gravar(engine: Engine, linha: dict[str, Any]) -> None:
    with engine.begin() as conexao:
        conexao.execute(scheduling_settings.insert().values(linha))


def test_linha_nao_default_e_lida_campo_a_campo(banco_limpo: Engine) -> None:
    _gravar(banco_limpo, _linha("t1"))
    _gravar(banco_limpo, _linha("t2", week_start="monday", min_rest_minutes=0))
    lida = PostgresScheduleConfigRepository(banco_limpo).find_settings(TenantId("t1"))
    assert lida is not None
    assert lida.calendar == OperationalCalendar(
        week_start=Weekday.THURSDAY, day_cutoff=DayCutoff(time(6, 15))
    )
    assert lida.validation == ValidationConfig(
        **_REGRAS,
        min_rest_minutes=601,
        daily_cap_minutes=602,
        weekly_cap_minutes=2603,
        workload_tolerance_minutes=4,
        workload_direction=WorkloadDirection.BOTH,
    )
    assert lida.validation.overlap.mode is EnforcementMode.BLOCK


def test_tenant_sem_linha_devolve_none(banco_limpo: Engine) -> None:
    _gravar(banco_limpo, _linha("t1"))
    assert PostgresScheduleConfigRepository(banco_limpo).find_settings(TenantId("t9")) is None


def test_corte_com_segundos_aceito_pela_check_levanta_ao_ser_lido(banco_limpo: Engine) -> None:
    """A `CHECK` não expressa minuto inteiro; a reidratação pelo construtor barra."""
    _gravar(banco_limpo, _linha("t1", day_cutoff=time(6, 15, 30)))
    with pytest.raises(InvalidDayCutoffError):
        PostgresScheduleConfigRepository(banco_limpo).find_settings(TenantId("t1"))


# --- gravação (Stage 4.8, L-CF3) -------------------------------------------------------------

_NAO_DEFAULT = SchedulingSettings(
    calendar=OperationalCalendar(week_start=Weekday.THURSDAY, day_cutoff=DayCutoff(time(6, 15))),
    validation=ValidationConfig(
        **_REGRAS,
        min_rest_minutes=601,
        daily_cap_minutes=602,
        weekly_cap_minutes=2603,
        workload_tolerance_minutes=4,
        workload_direction=WorkloadDirection.BOTH,
    ),
    notify_on_publish=True,
)


def test_gravada_pelo_adapter_volta_campo_a_campo(banco_limpo: Engine) -> None:
    repo = PostgresScheduleConfigRepository(banco_limpo)
    assert repo.save_settings(TenantId("t1"), _NAO_DEFAULT, expected_version=0) == 1
    assert repo.find_versioned_settings(TenantId("t1")) == VersionedSchedulingSettings(
        _NAO_DEFAULT, 1
    )
    with banco_limpo.connect() as conexao:
        linha = conexao.execute(scheduling_settings.select()).one()
    assert linha._asdict() == _linha("t1")


def test_duas_gravacoes_sobre_a_mesma_versao_uma_so_passa(banco_limpo: Engine) -> None:
    """A segunda espera o lock de linha da primeira e, relido o predicado, não casa mais."""
    repo = PostgresScheduleConfigRepository(banco_limpo)
    repo.save_settings(TenantId("t1"), _NAO_DEFAULT, expected_version=0)
    resultado: dict[str, object] = {}

    def segunda() -> None:
        try:
            resultado["versao"] = repo.save_settings(
                TenantId("t1"), _NAO_DEFAULT, expected_version=1
            )
        except SchedulingSettingsVersionConflictError as erro:
            resultado["erro"] = erro

    with banco_limpo.begin() as primeira:
        primeira.execute(
            scheduling_settings.update()
            .where(scheduling_settings.c.tenant_id == "t1", scheduling_settings.c.version == 1)
            .values(version=2)
        )
        concorrente = threading.Thread(target=segunda)
        concorrente.start()
        concorrente.join(timeout=1)
        assert concorrente.is_alive(), "a segunda gravação deveria esperar o lock da primeira"
    concorrente.join(timeout=10)
    erro = resultado.get("erro")
    assert isinstance(erro, SchedulingSettingsVersionConflictError), resultado
    assert (erro.expected_version, erro.current_version) == (1, 2)


def test_primeira_gravacao_concorrente_com_a_linha_ja_inserida_e_recusada(
    banco_limpo: Engine,
) -> None:
    _gravar(banco_limpo, _linha("t1"))
    with pytest.raises(SchedulingSettingsVersionConflictError) as excinfo:
        PostgresScheduleConfigRepository(banco_limpo).save_settings(
            TenantId("t1"), _NAO_DEFAULT, expected_version=0
        )
    assert excinfo.value.current_version == 1
