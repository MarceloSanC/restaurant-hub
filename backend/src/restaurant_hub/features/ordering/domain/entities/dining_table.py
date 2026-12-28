"""Entidade `DiningTable`: a mesa de uma unidade, com o código que vai no QR code dela.

**Não se apaga, desativa-se**: os atendimentos passados apontam para ela. Desativada, não abre
atendimento, e com atendimento aberto não se desativa.

Entidade **frozen**, igualdade por identidade.
"""

import dataclasses
from dataclasses import dataclass
from datetime import datetime
from typing import Final

from restaurant_hub.features.ordering.domain.entities.table_service import TableService
from restaurant_hub.features.ordering.domain.exceptions.errors import (
    InactiveTableError,
    InvalidIdentifierError,
    InvalidTableNameError,
    TableOccupiedError,
)
from restaurant_hub.features.ordering.domain.value_objects._text import text_defect
from restaurant_hub.features.ordering.domain.value_objects.identifiers import (
    DiningTableId,
    TableServiceId,
    TenantId,
    UnitId,
)
from restaurant_hub.features.ordering.domain.value_objects.table_code import TableCode

MAX_TABLE_NAME_LENGTH: Final = 40


@dataclass(frozen=True, eq=False)
class DiningTable:
    """Mesa de uma unidade.

    Attributes:
        id: identidade da mesa; não muda quando o código muda.
        tenant_id: o restaurante dono.
        unit_id: a unidade em que a mesa está.
        name: como a equipe a chama ("12", "Varanda 3"), verbatim e único na unidade.
        code: o que o QR code carrega.
        active: se a mesa está em uso.
    """

    id: DiningTableId
    tenant_id: TenantId
    unit_id: UnitId
    name: str
    code: TableCode
    active: bool = True

    def __post_init__(self) -> None:
        for value, entity in (
            (self.id, "mesa"),
            (self.tenant_id, "restaurante da mesa"),
            (self.unit_id, "unidade da mesa"),
        ):
            if not value.strip():
                raise InvalidIdentifierError(entity)
        defect = text_defect(self.name, MAX_TABLE_NAME_LENGTH)
        if defect is not None:
            raise InvalidTableNameError(defect)

    def edit(self, *, name: str | None, active: bool | None, occupied: bool) -> "DiningTable":
        """A mesa com o que foi informado; `None` deixa como está.

        Raises:
            TableOccupiedError: desativar a mesa com atendimento aberto.
            InvalidTableNameError: nome vazio, longo demais ou não gravável.
        """
        if active is False and occupied:
            raise TableOccupiedError(self.name)
        return dataclasses.replace(
            self,
            name=self.name if name is None else name,
            active=self.active if active is None else active,
        )

    def with_code(self, code: TableCode) -> "DiningTable":
        """A mesma mesa com outro código; o QR code anterior deixa de valer."""
        return dataclasses.replace(self, code=code)

    def open_service(self, service_id: TableServiceId, *, by: str, at: datetime) -> TableService:
        """Um atendimento novo desta mesa.

        Raises:
            InactiveTableError: a mesa está desativada.
        """
        if not self.active:
            raise InactiveTableError(self.name)
        return TableService(
            id=service_id,
            tenant_id=self.tenant_id,
            unit_id=self.unit_id,
            table_id=self.id,
            opened_by=by,
            opened_at=at,
        )

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, DiningTable):
            return NotImplemented
        return self.id == other.id

    def __hash__(self) -> int:
        return hash(self.id)
