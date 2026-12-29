"""Exceções de domínio do BC inventory (raiz `InventoryError`, ADR 3.9.0001).

Cada uma nomeia uma regra de `docs/domain/inventory/stock-ledger.md`. O que cada uma
vira para quem chamou é do adapter de entrada.
"""

from restaurant_hub.shared.domain.exceptions.base import DomainError


class InventoryError(DomainError):
    """Regra de negócio do estoque violada."""


class InvalidIdentifierError(InventoryError):
    """Identificador vazio, só-espaço ou com o byte NUL."""

    def __init__(self, entity: str) -> None:
        super().__init__(f"identificador inválido: {entity}")


class InvalidIngredientNameError(InventoryError):
    """Nome de insumo vazio ou com o byte NUL."""

    def __init__(self, reason: str) -> None:
        super().__init__(f"nome de insumo inválido: {reason}")


class InvalidQuantityError(InventoryError):
    """Quantidade que não é número, negativa, zero onde não cabe, ou com casas demais."""

    def __init__(self, reason: str) -> None:
        super().__init__(f"quantidade inválida: {reason}")


class InvalidEntryNoteError(InventoryError):
    """Observação de lançamento vazia, longa demais ou com o byte NUL."""

    def __init__(self, reason: str) -> None:
        super().__init__(f"observação inválida: {reason}")


class InvalidStockEntryError(InventoryError):
    """Lançamento incoerente com o próprio tipo ou com o saldo que declara."""

    def __init__(self, reason: str) -> None:
        super().__init__(f"lançamento inválido: {reason}")


class EntryNotReversibleError(InventoryError):
    """Contagem e estorno não se estornam: conta-se de novo, ou lança-se de novo."""

    def __init__(self, number: int, kind: str) -> None:
        super().__init__(f"o lançamento {number} é do tipo {kind!r} e não pode ser estornado")


class EntryAlreadyReversedError(InventoryError):
    """O lançamento já tem estorno; um segundo tiraria a quantidade duas vezes."""

    def __init__(self, number: int) -> None:
        super().__init__(f"o lançamento {number} já foi estornado")


class EntryPrecedesCountError(InventoryError):
    """Houve contagem depois do lançamento, e ela já corrigiu o saldo."""

    def __init__(self, number: int) -> None:
        super().__init__(
            f"o lançamento {number} é anterior a uma contagem, que já corrigiu o saldo; "
            "se o saldo está errado, conte de novo"
        )


# Stage 9.5 — ficha técnica (`docs/domain/inventory/recipes.md`).


class DuplicateRecipeIngredientError(InventoryError):
    """O mesmo insumo duas vezes na ficha: não se sabe se é soma ou engano."""

    def __init__(self, ingredient_id: str) -> None:
        super().__init__(f"insumo repetido na ficha técnica: {ingredient_id!r}")


class InvalidRecipeVersionError(InventoryError):
    """Versão de ficha menor que 1; a ficha que nunca foi gravada não tem versão."""

    def __init__(self, version: int) -> None:
        super().__init__(f"versão de ficha técnica inválida: {version}")
