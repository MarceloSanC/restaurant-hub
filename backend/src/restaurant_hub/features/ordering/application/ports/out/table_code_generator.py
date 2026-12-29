"""Port de saída: o sorteio do código da mesa.

**L-TC1** — cada chamada devolve um código novo, de fonte criptográfica e com pelo menos 128 bits
(ADR 11.1.0001 §2): nem o anterior, nem o id ou o nome da mesa ajudam a adivinhá-lo. Por isso o
port não recebe argumento, e o `IdGenerator` não serve: um UUID promete ser único, não secreto.
"""

from typing import Protocol

from restaurant_hub.features.ordering.domain.value_objects.table_code import TableCode


class TableCodeGenerator(Protocol):
    """Sorteia códigos de mesa."""

    def next_code(self) -> TableCode:
        """Um código novo (L-TC1)."""
        ...
