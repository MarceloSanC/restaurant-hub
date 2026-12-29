"""De que nota, e de que item dela, um lançamento veio."""

from dataclasses import dataclass
from typing import NewType

from restaurant_hub.features.inventory.domain.exceptions.errors import InvalidIdentifierError

InvoiceId = NewType("InvoiceId", str)


@dataclass(frozen=True)
class InvoiceOrigin:
    """A nota recebida e o número do item nela."""

    invoice_id: InvoiceId
    item_number: int

    def __post_init__(self) -> None:
        if not self.invoice_id.strip():
            raise InvalidIdentifierError("nota do lançamento")
