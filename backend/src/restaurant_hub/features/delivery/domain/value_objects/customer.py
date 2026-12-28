"""Value object `Customer`: quem recebe a entrega. Todo ele é dado pessoal (ADR 12.1.0002).

Não há cadastro de clientes: o cliente vive dentro da entrega e some dela quando vence o prazo de
guarda.
"""

from dataclasses import dataclass, field
from datetime import timedelta
from typing import Final

from restaurant_hub.features.delivery.domain.exceptions.errors import InvalidCustomerError
from restaurant_hub.features.delivery.domain.value_objects._text import text_defect
from restaurant_hub.features.delivery.domain.value_objects.phone import Phone

MAX_CUSTOMER_NAME_LENGTH: Final = 120
MAX_ADDRESS_LENGTH: Final = 300

# Por quanto tempo a entrega guarda o cliente e a observação, contado da criação dela.
CUSTOMER_DATA_RETENTION: Final = timedelta(days=90)


@dataclass(frozen=True)
class Customer:
    """Nome, endereço e telefone de quem recebe; `repr` não mostra nenhum deles.

    Raises:
        InvalidCustomerError: nome ou endereço vazio, longo demais ou não gravável.
    """

    name: str = field(repr=False)
    address: str = field(repr=False)
    phone: Phone | None = field(default=None, repr=False)

    def __post_init__(self) -> None:
        for label, value, limit in (
            ("nome", self.name, MAX_CUSTOMER_NAME_LENGTH),
            ("endereço", self.address, MAX_ADDRESS_LENGTH),
        ):
            defect = text_defect(value, limit)
            if defect is not None:
                raise InvalidCustomerError(label, defect)
