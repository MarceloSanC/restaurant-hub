"""Erros da camada de aplicação do BC ordering.

Duas raízes, uma por significado (ADR 3.9.0001): sob `OrderingError`, a regra que só o conjunto
gravado revela (nome repetido, mesa já aberta); sob `OrderingApplicationError`, o caso de uso que
não pôde ser atendido (recurso inexistente na unidade, versão que mudou).
"""

from restaurant_hub.features.ordering.domain.exceptions.errors import OrderingError
from restaurant_hub.shared.application.errors import ApplicationError


class OrderingApplicationError(ApplicationError):
    """Raiz das falhas de caso de uso de ordering que não são regra de negócio."""


class DiningTableNotFoundError(OrderingApplicationError):
    """Mesa inexistente na unidade; a de outra unidade ou restaurante é indistinguível."""

    def __init__(self, table_id: str) -> None:
        super().__init__(f"mesa não encontrada: {table_id!r}")


class TableServiceNotFoundError(OrderingApplicationError):
    """Atendimento inexistente na unidade; o alheio é indistinguível."""

    def __init__(self, service_id: str) -> None:
        super().__init__(f"atendimento não encontrado: {service_id!r}")


class OrderNotFoundError(OrderingApplicationError):
    """Pedido inexistente na unidade; o alheio é indistinguível."""

    def __init__(self, order_id: str) -> None:
        super().__init__(f"pedido não encontrado: {order_id!r}")


class OrderVersionConflictError(OrderingApplicationError):
    """Alguém mudou o pedido depois que esta pessoa o viu; ela relê e decide de novo."""

    def __init__(self, expected_version: int, current_version: int) -> None:
        super().__init__(
            f"o pedido mudou: versão esperada {expected_version}, versão atual {current_version}"
        )
        self.expected_version = expected_version
        self.current_version = current_version


class DuplicateTableNameError(OrderingError):
    """A unidade já tem mesa com este nome, ativa ou não."""

    def __init__(self, name: str) -> None:
        super().__init__(f"já existe mesa com o nome {name!r} na unidade")


class TableAlreadyOpenError(OrderingError):
    """A mesa já tem atendimento aberto."""

    def __init__(self, table_id: str) -> None:
        super().__init__(f"a mesa já tem atendimento aberto: {table_id!r}")
