"""Erros da camada de aplicação do BC inventory.

Duas raízes, uma por significado (ADR 3.9.0001): regra de negócio que só o conjunto gravado
revela descende de `InventoryError`; recurso inexistente e pedido malformado, de
`InventoryApplicationError`.
"""

from restaurant_hub.features.inventory.application.ports.out.product_read_port import ProductRecord
from restaurant_hub.features.inventory.domain.exceptions.errors import InventoryError
from restaurant_hub.features.inventory.domain.value_objects.identifiers import ProductId
from restaurant_hub.shared.application.errors import ApplicationError


class InventoryApplicationError(ApplicationError):
    """Raiz das falhas de caso de uso de estoque que não são regra de negócio."""


class IngredientNotFoundError(InventoryApplicationError):
    """Insumo inexistente no restaurante; o de outro restaurante é indistinguível."""

    def __init__(self, ingredient_id: str) -> None:
        super().__init__(f"insumo não encontrado: {ingredient_id!r}")


class StockEntryNotFoundError(InventoryApplicationError):
    """Lançamento inexistente no livro do insumo naquela unidade."""

    def __init__(self, number: int) -> None:
        super().__init__(f"lançamento não encontrado: {number}")


class InvalidStockRequestError(InventoryApplicationError):
    """Pedido malformado: recorte do histórico fora da faixa."""

    def __init__(self, reason: str) -> None:
        super().__init__(f"pedido de estoque inválido: {reason}")


class DuplicateIngredientNameError(InventoryError):
    """Já existe insumo com este nome no restaurante."""

    def __init__(self, name: str) -> None:
        super().__init__(f"já existe insumo com o nome {name!r}")


class IngredientInUseError(InventoryError):
    """Insumo com lançamento em alguma unidade não se apaga: o histórico ficaria sem dono."""

    def __init__(self, ingredient_id: str) -> None:
        super().__init__(f"insumo com lançamentos não pode ser apagado: {ingredient_id!r}")


# Stage 9.5 — ficha técnica.


class ProductNotFoundError(InventoryApplicationError):
    """Produto inexistente no restaurante; o de outro restaurante é indistinguível."""

    def __init__(self, product_id: str) -> None:
        super().__init__(f"produto não encontrado: {product_id!r}")


class RecipeVersionConflictError(InventoryApplicationError):
    """A ficha gravada não é a que o editor viu; quem recebe relê e refaz."""

    def __init__(self, expected_version: int, current_version: int) -> None:
        super().__init__(
            f"a ficha técnica mudou: versão esperada {expected_version}, "
            f"versão atual {current_version}"
        )
        self.expected_version = expected_version
        self.current_version = current_version


class IngredientInRecipeError(InventoryError):
    """Insumo usado em ficha técnica não se apaga: a ficha perderia um item sem ninguém ver.

    Attributes:
        product_ids: os produtos cuja ficha o usa, como o repositório os conhece.
        products: os mesmos, com nome, quando o use case já os leu de catalog.
    """

    def __init__(
        self,
        ingredient_id: str,
        product_ids: frozenset[ProductId],
        products: tuple[ProductRecord, ...] = (),
    ) -> None:
        super().__init__(f"insumo usado em ficha técnica não pode ser apagado: {ingredient_id!r}")
        self.product_ids = product_ids
        self.products = products
