"""O que mais de um use case de timeclock lê do mesmo jeito."""

from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from restaurant_hub.features.timeclock.application.errors import UnitTimezoneUnavailableError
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
