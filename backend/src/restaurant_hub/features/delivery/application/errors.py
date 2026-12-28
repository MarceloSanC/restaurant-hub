"""Erros da camada de aplicação do BC delivery (ADR 3.9.0001).

Sob `DeliveryApplicationError`, o caso de uso que não pôde ser atendido; a regra de negócio é do
domínio. Nenhuma mensagem leva dado do cliente (ADR 12.1.0002).
"""

from restaurant_hub.shared.application.errors import ApplicationError


class DeliveryApplicationError(ApplicationError):
    """Raiz das falhas de caso de uso de delivery que não são regra de negócio."""


class CourierNotFoundError(DeliveryApplicationError):
    """Entregador inexistente **na unidade consultada**; o de outra é indistinguível."""

    def __init__(self, courier_id: str) -> None:
        super().__init__(f"entregador não encontrado: {courier_id!r}")


class DeliveryNotFoundError(DeliveryApplicationError):
    """Entrega inexistente **na unidade consultada**; a de outra é indistinguível."""

    def __init__(self, delivery_id: str) -> None:
        super().__init__(f"entrega não encontrada: {delivery_id!r}")


class CourierVersionConflictError(DeliveryApplicationError):
    """A versão do entregador que o editor viu não é a gravada (ADR 12.1.0001)."""

    def __init__(self, expected_version: int, current_version: int) -> None:
        super().__init__(
            f"o entregador mudou: versão esperada {expected_version}, atual {current_version}"
        )


class DeliveryVersionConflictError(DeliveryApplicationError):
    """A versão da entrega sobre a qual se decidiu não é a gravada (ADR 12.1.0001)."""

    def __init__(self, expected_version: int, current_version: int) -> None:
        super().__init__(
            f"a entrega mudou: versão esperada {expected_version}, atual {current_version}"
        )


class InvalidDeliveryDayError(DeliveryApplicationError):
    """Dia pedido na ponta do calendário, sem começo ou fim representável."""

    def __init__(self) -> None:
        super().__init__("dia fora do calendário")


class UnitTimezoneUnavailableError(DeliveryApplicationError):
    """A unidade não tem um fuso utilizável, e sem ele não há "dia"."""

    def __init__(self, unit_id: str) -> None:
        super().__init__(f"fuso da unidade indisponível: {unit_id!r}")
