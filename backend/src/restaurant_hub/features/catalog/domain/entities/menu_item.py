"""Entidade `MenuItem`: os dados de cardápio de um produto (Stage 11.3, ADR 11.3.0001).

Um por produto, do **restaurante** inteiro: preço, descrição, ordem e se está no cardápio valem
em todas as unidades. O que varia por unidade é só o esgotado, que não mora aqui.

Tem versão própria, separada da do cadastro: mudar o preço não disputa com quem corrige o nome.
Produto cujo cardápio ninguém editou não tem linha gravada; vale o item com os valores iniciais,
na versão 0.
"""

import dataclasses
from dataclasses import dataclass
from typing import Final

from restaurant_hub.features.catalog.domain.exceptions.errors import (
    InvalidIdentifierError,
    InvalidMenuDescriptionError,
    InvalidMenuItemVersionError,
    InvalidMenuPositionError,
)
from restaurant_hub.features.catalog.domain.value_objects._text import text_defect
from restaurant_hub.features.catalog.domain.value_objects.identifiers import ProductId, TenantId
from restaurant_hub.features.catalog.domain.value_objects.price import Price

MAX_MENU_DESCRIPTION_LENGTH: Final = 500
MAX_MENU_POSITION: Final = 9_999

# A versão do item que nunca foi gravado.
UNWRITTEN_VERSION: Final = 0


@dataclass(frozen=True, eq=False)
class MenuItem:
    """O que o cardápio diz de um produto.

    Attributes:
        product_id: o produto; é também a identidade do item.
        tenant_id: o restaurante dono.
        price: o preço, ou `None` enquanto ninguém o definiu. Sem preço não aparece.
        description: texto para o cliente, ou `None`.
        position: a ordem, menor primeiro; empate sai por nome.
        on_menu: se o restaurante quer o produto no cardápio.
        version: a versão gravada; 0 é "nunca gravado".
    """

    product_id: ProductId
    tenant_id: TenantId
    price: Price | None = None
    description: str | None = None
    position: int = 0
    on_menu: bool = False
    version: int = UNWRITTEN_VERSION

    def __post_init__(self) -> None:
        if not self.product_id.strip():
            raise InvalidIdentifierError("produto")
        if not self.tenant_id.strip():
            raise InvalidIdentifierError("restaurante do produto")
        if self.description is not None:
            defect = text_defect(self.description, MAX_MENU_DESCRIPTION_LENGTH)
            if defect is not None:
                raise InvalidMenuDescriptionError(defect)
        if not 0 <= self.position <= MAX_MENU_POSITION:
            raise InvalidMenuPositionError(MAX_MENU_POSITION)
        if self.version < UNWRITTEN_VERSION:
            raise InvalidMenuItemVersionError(self.version)

    def edit(
        self, *, price: Price | None, description: str | None, position: int, on_menu: bool
    ) -> "MenuItem":
        """O mesmo item com os dados substituídos por inteiro, na versão seguinte."""
        return dataclasses.replace(
            self,
            price=price,
            description=description,
            position=position,
            on_menu=on_menu,
            version=self.version + 1,
        )

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, MenuItem):
            return NotImplemented
        return (self.tenant_id, self.product_id) == (other.tenant_id, other.product_id)

    def __hash__(self) -> int:
        return hash((self.tenant_id, self.product_id))
