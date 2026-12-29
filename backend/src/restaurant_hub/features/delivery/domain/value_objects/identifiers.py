"""Identificadores tipados do BC delivery, próprios dele (contrato `bc-independence`)."""

from typing import NewType

from restaurant_hub.features.delivery.domain.exceptions.errors import InvalidIdentifierError

CourierId = NewType("CourierId", str)
DeliveryId = NewType("DeliveryId", str)
RunId = NewType("RunId", str)
TenantId = NewType("TenantId", str)
UnitId = NewType("UnitId", str)


def require_identifier(value: str, entity: str) -> None:
    """Recusa identificador vazio, só-espaço ou com o byte NUL.

    Raises:
        InvalidIdentifierError: o valor não identifica nada.
    """
    if not value.strip() or "\x00" in value:
        raise InvalidIdentifierError(entity)
