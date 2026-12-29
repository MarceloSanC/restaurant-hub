"""Port de saída: o previsto contra o realizado, já conciliado pelo ponto (ADR 8.1.0001).

- **L-HA1 — endereço.** Só o ponto do par (restaurante, unidade).
- **L-HA2 — recorte.** Só os dias do intervalo, contados no fuso da unidade.
- **L-HA3 — desconhecido.** Hora que não se sabe vem `None`, e sem cobertura não há falta.

Leva o ator porque o ponto autoriza a própria leitura, além do que o hub já autorizou.
"""

from datetime import date
from typing import Protocol

from restaurant_hub.features.hub.application.ports.out.access_guard import Actor
from restaurant_hub.features.hub.domain.value_objects.facts import UnitAttendance
from restaurant_hub.features.hub.domain.value_objects.identifiers import TenantId, UnitId


class AttendanceReadPort(Protocol):
    """A leitura de ponto de que o hub depende."""

    def read_attendance(
        self, actor: Actor, tenant_id: TenantId, unit_id: UnitId, first_day: date, last_day: date
    ) -> UnitAttendance:
        """O ponto de `first_day` a `last_day`, inclusive (L-HA1 a L-HA3).

        Raises:
            Exception: a recusa do ponto, sem tradução.
        """
        ...
