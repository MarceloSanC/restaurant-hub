"""Exceções de domínio do BC hub, sob uma raiz (ADR 3.9.0001). O hub só lê: só o pedido falha."""

from restaurant_hub.shared.domain.exceptions.base import DomainError


class HubError(DomainError):
    """Erro de negócio do bounded context hub."""


class InvalidHubPeriodError(HubError):
    """Período invertido, longo demais ou fora dos anos aceitos."""

    def __init__(self, reason: str) -> None:
        super().__init__(f"período inválido: {reason}")


class InvalidIdentifierError(HubError):
    """Identificador vazio, só com espaço ou com o byte NUL (ADR 3.6.0002)."""

    def __init__(self, entity: str) -> None:
        super().__init__(f"identificador inválido: {entity}")
