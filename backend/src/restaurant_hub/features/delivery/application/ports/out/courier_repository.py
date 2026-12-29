"""Port de saída: persistência de `Courier`.

**As leis** (pelo contrato, contra o fake e contra o Postgres):

- **L-CO1 — tudo é da unidade.** Leitura e escrita filtram por restaurante e unidade; o entregador
  de outra é indistinguível do inexistente.
- **L-CO2 — `update` é condicional à versão anterior.** Grava só se a versão gravada for
  `courier.version - 1`; senão nada muda.
- **L-CO3 — ordem total**: por nome e, no empate, por id, em ordem de codepoint (ADR 3.3.0003).
- **L-CO4 — a chave do envio grava uma vez por unidade.** `add` com uma chave que já gravou não
  insere: devolve o entregador que ela gravou, **como está agora**. Vale também para dois envios
  simultâneos. Conferir se o pedido é o mesmo é de quem chama. Sem chave, sempre insere.

Não há remoção: entregador se desativa (ADR 12.1.0001).
"""

from typing import Protocol

from restaurant_hub.features.delivery.domain.entities.courier import Courier
from restaurant_hub.features.delivery.domain.value_objects.identifiers import (
    CourierId,
    TenantId,
    UnitId,
)


class CourierRepository(Protocol):
    """Os entregadores de cada unidade."""

    def add(self, courier: Courier, request_key: str | None = None) -> Courier:
        """Insere o entregador, ou devolve o que a chave já gravou (L-CO4)."""
        ...

    def update(self, courier: Courier) -> None:
        """Grava sobre a versão imediatamente anterior (L-CO2).

        Raises:
            CourierNotFoundError: não existe na unidade.
            CourierVersionConflictError: a versão gravada não é a anterior.
        """
        ...

    def find_by_id(
        self, tenant_id: TenantId, unit_id: UnitId, courier_id: CourierId
    ) -> Courier | None:
        """O entregador da unidade, ou `None` (L-CO1)."""
        ...

    def list_by_unit(
        self, tenant_id: TenantId, unit_id: UnitId, *, include_inactive: bool
    ) -> tuple[Courier, ...]:
        """Os entregadores da unidade (L-CO3)."""
        ...
