"""Entidade `Courier`: quem leva as entregas de uma unidade (ADR 12.1.0001).

**Não se apaga, desativa-se**: as entregas que fez continuam apontando para ele. Entidade frozen;
igualdade por identidade.
"""

import dataclasses
from dataclasses import dataclass, field
from typing import Final

from restaurant_hub.features.delivery.domain.exceptions.errors import (
    InactiveCourierError,
    InvalidCourierNameError,
    InvalidDeliveryRecordError,
)
from restaurant_hub.features.delivery.domain.value_objects._text import text_defect
from restaurant_hub.features.delivery.domain.value_objects.identifiers import (
    CourierId,
    TenantId,
    UnitId,
    require_identifier,
)
from restaurant_hub.features.delivery.domain.value_objects.phone import Phone

MAX_COURIER_NAME_LENGTH: Final = 120
FIRST_VERSION: Final = 1


@dataclass(frozen=True, eq=False)
class Courier:
    """Entregador da unidade.

    Attributes:
        name: nome verbatim; não é único, porque há homônimos.
        active: se pode receber entrega nova.
        version: a versão gravada, para a edição concorrente.
    """

    id: CourierId
    tenant_id: TenantId
    unit_id: UnitId
    name: str = field(repr=False)
    phone: Phone = field(repr=False)
    active: bool = True
    version: int = FIRST_VERSION

    def __post_init__(self) -> None:
        require_identifier(self.id, "entregador")
        require_identifier(self.tenant_id, "restaurante do entregador")
        require_identifier(self.unit_id, "unidade do entregador")
        defect = text_defect(self.name, MAX_COURIER_NAME_LENGTH)
        if defect is not None:
            raise InvalidCourierNameError(defect)
        if self.version < FIRST_VERSION:
            raise InvalidDeliveryRecordError("versão do entregador menor que 1")

    def edit(self, *, name: str, phone: Phone, active: bool) -> "Courier":
        """O mesmo entregador com o cadastro substituído, na versão seguinte."""
        return dataclasses.replace(
            self, name=name, phone=phone, active=active, version=self.version + 1
        )

    def require_active(self) -> None:
        """Recusa o entregador desativado.

        Raises:
            InactiveCourierError: está desativado.
        """
        if not self.active:
            raise InactiveCourierError(self.id)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Courier):
            return NotImplemented
        return self.id == other.id

    def __hash__(self) -> int:
        return hash(self.id)
