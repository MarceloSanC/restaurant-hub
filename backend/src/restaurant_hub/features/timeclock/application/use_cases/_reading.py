"""O que mais de um use case de timeclock lê do mesmo jeito."""

from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from restaurant_hub.features.timeclock.application.errors import UnitTimezoneUnavailableError
from restaurant_hub.features.timeclock.application.ports.out.clock_source_catalog import (
    ClockSourceCatalog,
)
from restaurant_hub.features.timeclock.application.ports.out.time_record_source import (
    ClockPerson,
    ClockSourceRef,
    TimeRecordSource,
)
from restaurant_hub.features.timeclock.application.ports.out.tolerance_config_repository import (
    ToleranceConfigRepository,
)
from restaurant_hub.features.timeclock.application.ports.out.unit_timezone_port import (
    UnitTimezonePort,
)
from restaurant_hub.features.timeclock.domain.value_objects.identifiers import TenantId, UnitId
from restaurant_hub.features.timeclock.domain.value_objects.tolerance_config import (
    ToleranceConfig,
)


def zone_of(timezones: UnitTimezonePort, tenant_id: TenantId, unit_id: UnitId) -> ZoneInfo:
    """O fuso da unidade.

    Raises:
        UnitTimezoneUnavailableError: unidade desconhecida, ou chave que este servidor não
            carrega. Seguir com outro fuso daria um relatório errado com cara de certo.
    """
    key = timezones.find_timezone(tenant_id, unit_id)
    if key is None:
        raise UnitTimezoneUnavailableError(unit_id)
    try:
        return ZoneInfo(key)
    except (ZoneInfoNotFoundError, ValueError) as error:
        raise UnitTimezoneUnavailableError(unit_id) from error


def tolerances_of(config: ToleranceConfigRepository, tenant_id: TenantId) -> ToleranceConfig:
    """As tolerâncias gravadas, ou o default do domínio."""
    return config.find_tolerances(tenant_id) or ToleranceConfig.default()


def clock_people(
    source: TimeRecordSource,
    catalog: ClockSourceCatalog,
    timezones: UnitTimezonePort,
    tenant_id: TenantId,
    unit_id: UnitId,
) -> tuple[ClockPerson, ...]:
    """As pessoas de todos os relógios da unidade, lidas agora. A lista é da **empresa**.

    Raises:
        TimeRecordSourceError: um relógio da unidade não pôde ser lido.
        UnitTimezoneUnavailableError: sem o fuso da unidade.
    """
    zone = zone_of(timezones, tenant_id, unit_id)
    return tuple(
        person
        for configured in catalog.list_unit_sources(tenant_id, unit_id)
        for person in source.list_people(ClockSourceRef(tenant_id, configured.source_id, zone.key))
    )
