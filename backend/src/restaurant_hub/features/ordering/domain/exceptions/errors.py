"""Exceções de domínio do BC ordering (raiz `OrderingError`, ADR 3.9.0001).

Cada uma nomeia uma regra de `docs/domain/ordering/table-orders.md`. O que cada uma vira para
quem chamou é do adapter de entrada.
"""

from restaurant_hub.shared.domain.exceptions.base import DomainError


class OrderingError(DomainError):
    """Regra de negócio do pedido em mesa violada."""


class InvalidIdentifierError(OrderingError):
    """Identificador vazio, só-espaço ou com o byte NUL."""

    def __init__(self, entity: str) -> None:
        super().__init__(f"identificador inválido: {entity}")


class InvalidTableNameError(OrderingError):
    """Nome de mesa vazio, longo demais ou que não é texto gravável."""

    def __init__(self, reason: str) -> None:
        super().__init__(f"nome de mesa inválido: {reason}")


class InvalidTableCodeError(OrderingError):
    """Código de mesa curto demais para não ser adivinhado, ou que não cabe numa URL.

    A mensagem não repete o código: ele é o que dá acesso à mesa.
    """

    def __init__(self) -> None:
        super().__init__("código de mesa inválido")


class InactiveTableError(OrderingError):
    """Mesa desativada não abre atendimento."""

    def __init__(self, table_name: str) -> None:
        super().__init__(f"a mesa {table_name!r} está desativada")


class TableOccupiedError(OrderingError):
    """Mesa com atendimento aberto não se desativa."""

    def __init__(self, table_name: str) -> None:
        super().__init__(f"a mesa {table_name!r} tem atendimento aberto")


class InvalidTableServiceError(OrderingError):
    """Atendimento incoerente: encerrado sem autor, ou instante sem fuso."""

    def __init__(self, reason: str) -> None:
        super().__init__(f"atendimento inválido: {reason}")


class TableServiceClosedError(OrderingError):
    """O atendimento já foi encerrado: não recebe pedido nem se encerra de novo."""

    def __init__(self, service_id: str) -> None:
        super().__init__(f"atendimento já encerrado: {service_id!r}")


class PendingOrdersError(OrderingError):
    """Ainda há pedido na cozinha ou por entregar: a conta não está fechada."""

    def __init__(self, pending: int) -> None:
        super().__init__(
            f"há {pending} pedido(s) sem entregar; entregue ou cancele antes de encerrar"
        )
        self.pending = pending


class InvalidPriceError(OrderingError):
    """Preço negativo, alto demais, não numérico ou com mais de duas casas."""

    def __init__(self, reason: str) -> None:
        super().__init__(f"preço inválido: {reason}")


class InvalidOrderItemError(OrderingError):
    """Item de pedido com produto, nome, quantidade ou observação inválidos."""

    def __init__(self, reason: str) -> None:
        super().__init__(f"item de pedido inválido: {reason}")


class InvalidOrderError(OrderingError):
    """Pedido sem item, com itens demais, ou incoerente com o próprio estado."""

    def __init__(self, reason: str) -> None:
        super().__init__(f"pedido inválido: {reason}")


class InvalidStatusTransitionError(OrderingError):
    """O pedido não passa deste estado para aquele."""

    def __init__(self, current: str, target: str) -> None:
        super().__init__(f"o pedido está em {current!r} e não pode passar para {target!r}")


# --- o envio ao caixa (Stage 11.5) ---


class InvalidTillSubmissionError(OrderingError):
    """Envio ao caixa incoerente, ou numa passagem que o estado dele não permite."""

    def __init__(self, reason: str) -> None:
        super().__init__(f"envio ao caixa inválido: {reason}")


class TillTaskChangedError(OrderingError):
    """O que falta fazer no caixa não é mais o que a pessoa viu na tela."""

    def __init__(self, task: str) -> None:
        super().__init__(f"não é {task!r} o que falta neste pedido; atualize a lista do caixa")


class TillHoldRefusedError(OrderingError):
    """Só se tira da fila do caixa o pedido que ainda espera, e que não foi cancelado."""

    def __init__(self) -> None:
        super().__init__("este pedido não espera mais o envio; atualize a lista do caixa")


class TillResendRefusedError(OrderingError):
    """Só se reenvia o pedido que falhou ou ficou sem certeza, e que não foi cancelado."""

    def __init__(self) -> None:
        super().__init__("este pedido não pode ser reenviado ao caixa; atualize a lista do caixa")
