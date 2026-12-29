"""Use case: as unidades ligadas a uma loja do PDV, para o comando agendado (Stage 10.4).

**Sem ator e sem autorização, por exclusão registrada** (ADR 0.0.0020 §5, ADR 10.4.0001 §2): o
comando precisa saber quais restaurantes existem antes de pedir o ator de cada um. Devolve só
endereços e não tem rota; ler e gravar a venda de cada unidade é autorizado.
"""

from restaurant_hub.features.pos.application.dtos.results import (
    LinkedUnitResult,
    to_linked_unit_result,
)
from restaurant_hub.features.pos.application.ports.out.shop_link_repository import (
    ShopLinkRepository,
)


class ListLinkedUnitsUseCase:
    """As unidades com loja, de todos os restaurantes."""

    def __init__(self, links: ShopLinkRepository) -> None:
        self._links = links

    def execute(self) -> tuple[LinkedUnitResult, ...]:
        """Em ordem de restaurante e unidade."""
        return tuple(to_linked_unit_result(unit) for unit in self._links.list_linked_units())
