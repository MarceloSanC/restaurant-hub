"""Erros da camada de aplicação do BC billing (ADR 3.9.0001).

Sob `BillingApplicationError`, o caso de uso que não pôde ser atendido. As regras da assinatura
são do domínio e sobem como estão.
"""

from restaurant_hub.shared.application.errors import ApplicationError


class BillingApplicationError(ApplicationError):
    """Raiz das falhas de caso de uso de billing que não são regra de negócio."""


class RestaurantNotFoundError(BillingApplicationError):
    """Restaurante que identity não conhece."""

    def __init__(self, tenant_id: str) -> None:
        super().__init__(f"restaurante não encontrado: {tenant_id!r}")


class CollectionNotFoundError(BillingApplicationError):
    """Cobrança recorrente que o provedor de pagamento não conhece."""

    def __init__(self, reference: str) -> None:
        super().__init__(f"cobrança recorrente não encontrada no provedor: {reference!r}")
