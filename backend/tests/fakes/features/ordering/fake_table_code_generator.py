"""Fake de `TableCodeGenerator`: códigos previsíveis e todos diferentes."""

from restaurant_hub.features.ordering.application.ports.out.table_code_generator import (
    TableCodeGenerator,
)
from restaurant_hub.features.ordering.domain.value_objects.table_code import TableCode


class FakeTableCodeGenerator:
    """`code-000…1`, `code-000…2`, na ordem das chamadas."""

    def __init__(self) -> None:
        self._counter = 0

    def next_code(self) -> TableCode:
        self._counter += 1
        return TableCode(f"code-{self._counter:017d}")


_conforms: TableCodeGenerator = FakeTableCodeGenerator()
