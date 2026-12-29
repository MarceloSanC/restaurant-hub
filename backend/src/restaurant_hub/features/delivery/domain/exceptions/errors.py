"""Exceções de domínio do bounded context delivery.

Todas herdam de `DeliveryError` (sobre `DomainError`) e nomeiam a regra violada (ADR 3.9.0001).

**Nenhuma mensagem repete o que foi digitado** (ADR 12.1.0002): nome, telefone e endereço são dado
pessoal, e a mensagem pode acabar num log. Diz-se qual campo está errado e por quê.
"""

from restaurant_hub.shared.domain.exceptions.base import DomainError


class DeliveryError(DomainError):
    """Erro de negócio do bounded context delivery."""


class InvalidIdentifierError(DeliveryError):
    """Identificador vazio, só-espaço ou com o byte NUL."""

    def __init__(self, entity: str) -> None:
        super().__init__(f"identificador de {entity} inválido")


class InvalidCourierNameError(DeliveryError):
    """Nome de entregador fora do que o domínio aceita."""

    def __init__(self, reason: str) -> None:
        super().__init__(f"nome do entregador {reason}")


class InvalidPhoneError(DeliveryError):
    """Telefone fora do que o domínio aceita. "Sem telefone" é `None`, nunca vazio."""

    def __init__(self, reason: str) -> None:
        super().__init__(f"telefone {reason}")


class InvalidCustomerError(DeliveryError):
    """Nome ou endereço do cliente fora do que o domínio aceita."""

    def __init__(self, field: str, reason: str) -> None:
        super().__init__(f"{field} do cliente {reason}")


class InvalidAmountDueError(DeliveryError):
    """Valor a receber negativo, com casas demais ou acima do teto."""

    def __init__(self, reason: str) -> None:
        super().__init__(f"valor a receber {reason}")


class InvalidDeliveryNoteError(DeliveryError):
    """Observação fora do que o domínio aceita. "Sem observação" é `None`, nunca vazia."""

    def __init__(self, reason: str) -> None:
        super().__init__(f"observação da entrega {reason}")


class InvalidDeliveryRecordError(DeliveryError):
    """Entregador ou entrega num estado que nenhuma operação produz."""

    def __init__(self, reason: str) -> None:
        super().__init__(f"registro inconsistente: {reason}")


class InvalidDeliveryTransitionError(DeliveryError):
    """A entrega não pode ir do estado em que está para o pedido."""

    def __init__(self, current: str, target: str) -> None:
        super().__init__(f"a entrega está {current!r} e não pode passar a {target!r}")


class DeliveryAlreadyFinishedError(DeliveryError):
    """Entrega encerrada não se corrige."""

    def __init__(self) -> None:
        super().__init__("a entrega já foi encerrada e não pode ser alterada")


class InactiveCourierError(DeliveryError):
    """Entregador desativado não recebe entrega nova."""

    def __init__(self, courier_id: str) -> None:
        super().__init__(f"entregador desativado: {courier_id!r}")
