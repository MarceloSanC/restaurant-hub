"""Port de saída: os registros de funcionário que o ponto mostra (ADR 7.4.0002).

- **L-SM1 — endereço.** Só registros do par (restaurante, unidade).
- **L-SM2 — lote.** Um `StaffMember` por id pedido que é da unidade, ativo **ou não**; id
  desconhecido ou de outra unidade é omitido.

Não autoriza, e nenhuma ordem é garantida.
"""

from dataclasses import dataclass
from typing import Protocol

from restaurant_hub.features.timeclock.domain.value_objects.identifiers import (
    EmployeeId,
    TenantId,
    UnitId,
)


@dataclass(frozen=True)
class StaffMember:
    """O registro como o ponto o lê: quem é, como se chama hoje e se está ativo."""

    employee_id: EmployeeId
    display_name: str
    active: bool


class StaffReadPort(Protocol):
    """A leitura de staff de que timeclock depende."""

    def list_members(
        self, tenant_id: TenantId, unit_id: UnitId, employee_ids: frozenset[EmployeeId]
    ) -> tuple[StaffMember, ...]:
        """Os registros pedidos que são da unidade (L-SM1, L-SM2)."""
        ...
