"""O plano: as condições comerciais, que vêm da configuração e nunca do código.

Há um plano só, com valor único por unidade (premissa do roadmap, §"Steps 9 a 13"). O preço
pode não estar definido: a assinatura e os pagamentos funcionam sem ele, e só o valor mensal
fica sem resposta.
"""

from dataclasses import dataclass
from decimal import Decimal

from restaurant_hub.features.billing.domain.exceptions.errors import InvalidPlanError
from restaurant_hub.features.billing.domain.value_objects.money import Money


@dataclass(frozen=True)
class Plan:
    """As condições em vigor.

    Attributes:
        unit_price: o valor mensal de cada unidade; `None` enquanto não foi definido.
        trial_days: quantos dias dura o teste de quem se cadastra.
        overdue_grace_days: por quantos dias a assinatura fica em atraso antes de suspensa.
        blocks_writes: se o restaurante suspenso ou cancelado fica só com a consulta (ADR
            13.4.0001). Desligado enquanto não há cobrança: a assinatura segue sem efeito.
    """

    unit_price: Money | None
    trial_days: int
    overdue_grace_days: int
    blocks_writes: bool = False

    def __post_init__(self) -> None:
        if self.trial_days < 1:
            raise InvalidPlanError("o teste dura ao menos um dia")
        if self.overdue_grace_days < 0:
            raise InvalidPlanError("a tolerância de atraso não pode ser negativa")

    def monthly_amount(self, unit_count: int) -> Decimal | None:
        """O valor mensal de `unit_count` unidades, ou `None` sem preço definido."""
        if self.unit_price is None:
            return None
        return self.unit_price.amount * unit_count
