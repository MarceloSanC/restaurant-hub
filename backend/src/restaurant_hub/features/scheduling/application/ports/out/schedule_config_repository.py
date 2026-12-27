"""Port de saída: a configuração de escala do restaurante (calendário + validação).

A configuração é do tenant (ADR 4.1.0003). Um tenant que nunca a gravou não tem
configuração: o port devolve `None` e o **use case** aplica os defaults de domínio, num
sítio só (`use_cases/_inputs.py`, concept §5.12) — o port não inventa default.

`SchedulingSettings` não define método algum (regra 10 do `check_layout`).

**As leis** (suíte `test_schedule_config_repository_laws.py`, contra o fake e o Postgres):

- **L-CF1** — `find_settings` devolve a configuração gravada **do tenant pedido**, ou `None` —
  nunca a de outro tenant.
- **L-CF2** (Stage 4.8, ADR 4.8.0001) — `find_versioned_settings` devolve a mesma configuração
  de `find_settings` com a sua versão (`>= 1`), ou `None` — nunca a de outro tenant.
- **L-CF3** (Stage 4.8) — `save_settings` grava a configuração inteira e devolve a versão nova
  (`expected_version + 1`) **só** se `expected_version` é a versão gravada (0 quando o tenant
  nunca gravou); senão levanta `SchedulingSettingsVersionConflictError` com a versão atual e
  não grava nada. Nunca toca a configuração de outro tenant. A comparação e a escrita são
  atômicas: de duas gravações sobre a mesma versão, uma só passa.
"""

from dataclasses import dataclass
from typing import Protocol

from restaurant_hub.features.scheduling.domain.value_objects.identifiers import TenantId
from restaurant_hub.features.scheduling.domain.value_objects.operational_calendar import (
    OperationalCalendar,
)
from restaurant_hub.features.scheduling.domain.value_objects.validation_config import (
    ValidationConfig,
)


@dataclass(frozen=True)
class SchedulingSettings:
    """O calendário operacional, a configuração de validação e o aviso de publicação do tenant.

    Attributes:
        calendar: o calendário operacional.
        validation: a configuração de validação.
        notify_on_publish: "sempre notificar alterações na escala" (Stage 4.6, ADR 4.6.0001) —
            publicar envia e-mail aos funcionários afetados. O default é desligado, e é o
            dos tenants que nunca gravaram (`_inputs.default_settings`).
    """

    calendar: OperationalCalendar
    validation: ValidationConfig
    notify_on_publish: bool = False


@dataclass(frozen=True)
class VersionedSchedulingSettings:
    """A configuração gravada do tenant e a versão dela (ADR 4.8.0001 §2).

    Attributes:
        settings: a configuração gravada.
        version: a versão da gravação, `>= 1`; a primeira gravação é a 1.
    """

    settings: SchedulingSettings
    version: int


class ScheduleConfigRepository(Protocol):
    """Leitura e gravação da configuração de escala do tenant."""

    def find_settings(self, tenant_id: TenantId) -> SchedulingSettings | None:
        """A configuração gravada do tenant, ou `None` (L-CF1)."""
        ...

    def find_versioned_settings(self, tenant_id: TenantId) -> VersionedSchedulingSettings | None:
        """A configuração gravada do tenant com a versão, ou `None` (L-CF2)."""
        ...

    def save_settings(
        self, tenant_id: TenantId, settings: SchedulingSettings, *, expected_version: int
    ) -> int:
        """Grava a configuração inteira sobre `expected_version` e devolve a versão nova (L-CF3).

        Raises:
            SchedulingSettingsVersionConflictError: a versão gravada não é a esperada.
        """
        ...
