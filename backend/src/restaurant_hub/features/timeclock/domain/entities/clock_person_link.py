"""Entidade ClockPersonLink — liga a pessoa do relógio a um registro da unidade.

Vive aqui, e não em staff, que não guarda documento (ADR 7.1.0001 §Decision 7). As duas
unicidades (uma referência por registro e um registro por referência, na unidade) falam do
conjunto de vínculos: são cobradas por quem grava (Stage 7.4).
"""

from dataclasses import dataclass

from restaurant_hub.features.timeclock.domain.exceptions.errors import InvalidIdentifierError
from restaurant_hub.features.timeclock.domain.value_objects.identifiers import (
    EmployeeId,
    PersonRef,
    TenantId,
    UnitId,
)


@dataclass(frozen=True)
class ClockPersonLink:
    """Vínculo confirmado por uma pessoa. Identidade: restaurante, unidade e referência."""

    tenant_id: TenantId
    unit_id: UnitId
    person_ref: PersonRef
    employee_id: EmployeeId

    def __post_init__(self) -> None:
        named = {
            "restaurante": self.tenant_id,
            "unidade": self.unit_id,
            "pessoa no relógio": self.person_ref,
            "funcionário": self.employee_id,
        }
        for name, value in named.items():
            if not value.strip():
                raise InvalidIdentifierError(name)
