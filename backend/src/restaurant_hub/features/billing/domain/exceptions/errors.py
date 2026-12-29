"""Exceções de domínio do BC billing (raiz `BillingError`, ADR 3.9.0001).

Cada uma nomeia uma regra de `docs/domain/billing/subscription.md`. O que cada uma vira para
quem chamou é do adapter de entrada.
"""

from datetime import date

from restaurant_hub.shared.domain.exceptions.base import DomainError


class BillingError(DomainError):
    """Regra de negócio da assinatura violada."""


class InvalidIdentifierError(BillingError):
    """Identificador vazio, só-espaço ou com o byte NUL."""

    def __init__(self, entity: str) -> None:
        super().__init__(f"identificador inválido: {entity}")


class InvalidMoneyError(BillingError):
    """Valor que não é número, não é positivo, passa do teto ou tem mais de duas casas."""

    def __init__(self, reason: str) -> None:
        super().__init__(f"valor inválido: {reason}")


class InvalidPlanError(BillingError):
    """Condição do plano fora do possível."""

    def __init__(self, reason: str) -> None:
        super().__init__(f"plano inválido: {reason}")


class InvalidSubscriptionError(BillingError):
    """Datas da assinatura incoerentes entre si."""

    def __init__(self, reason: str) -> None:
        super().__init__(f"assinatura inválida: {reason}")


class InvalidReceiptError(BillingError):
    """Recebimento sem fuso no registro ou com data no futuro."""

    def __init__(self, reason: str) -> None:
        super().__init__(f"recebimento inválido: {reason}")


class PeriodAlreadyPaidError(BillingError):
    """O período já foi pago com outro valor ou outra data; o pedido não o altera."""

    def __init__(self, starts_on: date) -> None:
        super().__init__(
            f"o período que começa em {starts_on.isoformat()} já está pago, "
            "com outro valor ou outra data de recebimento"
        )


class NotTheNextPeriodError(BillingError):
    """O pagamento nomeia um período que não é o próximo a pagar.

    Attributes:
        expected: o início do próximo período a pagar.
    """

    def __init__(self, starts_on: date, expected: date) -> None:
        super().__init__(
            f"o próximo período a pagar começa em {expected.isoformat()}, "
            f"não em {starts_on.isoformat()}"
        )
        self.expected = expected


# --- Stage 13.5: cadastro público ---


class InvalidSignupError(BillingError):
    """Dado do cadastro que falta, passa do tamanho ou tem caractere inválido."""

    def __init__(self, reason: str) -> None:
        super().__init__(f"cadastro inválido: {reason}")


class SubscriptionReadOnlyError(BillingError):
    """Escrita de um restaurante suspenso ou cancelado, que só consulta (ADR 13.4.0001).

    A mensagem vai para a tela de qualquer papel: não traz data nem valor da assinatura.
    """

    def __init__(self) -> None:
        super().__init__("a assinatura do restaurante não está em dia: só é possível consultar")
