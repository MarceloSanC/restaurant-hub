"""Ponto de reposição: o saldo em que um insumo de uma unidade precisa ser comprado de novo.

É configuração da unidade, e não do livro: muda e some sem deixar histórico
(`docs/domain/inventory/replenishment.md`).
"""

from dataclasses import dataclass
from decimal import Decimal

from restaurant_hub.features.inventory.domain.value_objects.measure import Quantity
from restaurant_hub.features.inventory.domain.value_objects.stock_address import StockAddress


@dataclass(frozen=True)
class ReorderPoint:
    """O ponto de um insumo numa unidade. Zero vale: é "avise quando acabar"."""

    address: StockAddress
    quantity: Quantity

    def reached(self, balance: Decimal) -> bool:
        """O saldo está no ponto ou abaixo dele."""
        return balance <= self.quantity.amount

    def crossed(self, before: Decimal, after: Decimal) -> bool:
        """O saldo estava acima do ponto e deixou de estar."""
        return not self.reached(before) and self.reached(after)

    def shortfall(self, balance: Decimal) -> Decimal:
        """Quanto falta para voltar ao ponto; zero no ponto ou acima dele."""
        return max(self.quantity.amount - balance, Decimal(0))
