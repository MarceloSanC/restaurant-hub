"""Value object `OrderAuthor`: quem fez o pedido — um atendente, ou a própria mesa.

O pedido da mesa vem do cliente pelo QR code (ADR 11.4.0001), sem conta e sem nome: a autoria dele
é a mesa do atendimento. O do atendente guarda a conta.
"""

from dataclasses import dataclass
from enum import StrEnum

from restaurant_hub.features.ordering.domain.exceptions.errors import InvalidOrderError


class AuthorKind(StrEnum):
    """De onde o pedido veio."""

    ATTENDANT = "attendant"
    TABLE = "table"


@dataclass(frozen=True)
class OrderAuthor:
    """O autor; `user_id` existe se, e só se, foi um atendente."""

    kind: AuthorKind
    user_id: str | None = None

    def __post_init__(self) -> None:
        if self.kind is AuthorKind.TABLE:
            if self.user_id is not None:
                raise InvalidOrderError("pedido feito pela mesa não tem conta")
        elif self.user_id is None or not self.user_id.strip():
            raise InvalidOrderError("pedido do atendente sem a conta dele")

    @classmethod
    def attendant(cls, user_id: str) -> "OrderAuthor":
        """O atendente de conta `user_id`."""
        return cls(AuthorKind.ATTENDANT, user_id)

    @classmethod
    def table(cls) -> "OrderAuthor":
        """O cliente, pela mesa do atendimento."""
        return cls(AuthorKind.TABLE)
