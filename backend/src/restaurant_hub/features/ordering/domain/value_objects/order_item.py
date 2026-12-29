"""Value object `OrderItem`: uma linha do pedido, com nome e preço **copiados** do cardápio.

A cópia é a regra (ADR 0.0.0034 §4): mudar o cardápio não altera pedido já feito. O id do produto
fica só para achar o produto depois; nada do pedido se lê por ele.
"""

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Final

from restaurant_hub.features.ordering.domain.exceptions.errors import InvalidOrderItemError
from restaurant_hub.features.ordering.domain.value_objects._text import text_defect
from restaurant_hub.features.ordering.domain.value_objects.identifiers import ProductId
from restaurant_hub.features.ordering.domain.value_objects.price import Price

MAX_PRODUCT_ID_LENGTH: Final = 200
MAX_ITEM_NAME_LENGTH: Final = 120
MAX_ITEM_NOTE_LENGTH: Final = 200
MAX_ITEM_QUANTITY: Final = 99


@dataclass(frozen=True)
class OrderItem:
    """Quantas unidades de um produto, e a que preço.

    Attributes:
        product_id: o produto de catalog, opaco aqui.
        name: o nome no instante do pedido.
        unit_price: o preço de uma unidade no instante do pedido.
        quantity: de 1 a 99.
        note: pedido à cozinha ("sem cebola"), ou `None`.
    """

    product_id: ProductId
    name: str
    unit_price: Price
    quantity: int
    # Texto livre do cliente, que pode trazer nome ou alergia: fora do `repr`, e do log.
    note: str | None = field(default=None, repr=False)

    def __post_init__(self) -> None:
        self._check("o produto", self.product_id, MAX_PRODUCT_ID_LENGTH)
        self._check("o nome", self.name, MAX_ITEM_NAME_LENGTH)
        if self.note is not None:
            self._check("a observação", self.note, MAX_ITEM_NOTE_LENGTH)
        if not 1 <= self.quantity <= MAX_ITEM_QUANTITY:
            raise InvalidOrderItemError(f"a quantidade vai de 1 a {MAX_ITEM_QUANTITY}")

    @property
    def total(self) -> Decimal:
        """Preço unitário vezes quantidade."""
        return self.unit_price.amount * self.quantity

    @staticmethod
    def _check(label: str, value: str, max_length: int) -> None:
        defect = text_defect(value, max_length)
        if defect is not None:
            raise InvalidOrderItemError(f"{label} {defect}")
