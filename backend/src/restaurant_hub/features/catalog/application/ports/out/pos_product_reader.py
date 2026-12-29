"""Port de saída: os produtos cadastrados no PDV do restaurante (Stage 10.5)."""

from dataclasses import dataclass
from typing import Protocol

from restaurant_hub.features.catalog.domain.value_objects.identifiers import TenantId


@dataclass(frozen=True)
class PosProduct:
    """Um produto do PDV, como o PDV o descreve: nada aqui foi validado."""

    code: str
    name: str
    active: bool


class PosProductReader(Protocol):
    """Lê o cadastro do PDV na hora."""

    def list_products(self, tenant_id: TenantId) -> tuple[PosProduct, ...]:
        """Os produtos, um por código, na ordem do PDV.

        Raises:
            PosNotReadyError: o restaurante não ligou o PDV, ou as chaves não servem mais.
            PosUnavailableError: não deu para consultar agora; repetir depois pode resolver.
            PosUnexpectedAnswerError: o PDV respondeu o que não se entende.
        """
        ...
