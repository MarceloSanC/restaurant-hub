"""O link do entregador: quem o tem vê uma saída e marca as paradas dela (ADR 12.4.0001).

Guarda só a impressão digital do valor. É da saída **e do entregador dela**: trocado o entregador na
montagem, o link que o anterior recebeu deixa de abrir.
"""

from dataclasses import dataclass, field
from datetime import datetime

from restaurant_hub.features.delivery.domain.entities.delivery_run import DeliveryRun
from restaurant_hub.features.delivery.domain.exceptions.errors import RunAlreadyClosedError
from restaurant_hub.features.delivery.domain.value_objects.identifiers import (
    CourierId,
    RunId,
    TenantId,
    UnitId,
)


@dataclass(frozen=True)
class CourierLink:
    """O link de uma saída; há no máximo um por saída."""

    run_id: RunId
    tenant_id: TenantId
    unit_id: UnitId
    courier_id: CourierId
    fingerprint: str = field(repr=False)
    issued_at: datetime

    @classmethod
    def issue(cls, run: DeliveryRun, fingerprint: str, at: datetime) -> "CourierLink":
        """Um link para a saída aberta, em montagem ou em rota.

        Raises:
            RunAlreadyClosedError: a saída foi encerrada ou cancelada.
        """
        if not run.status.is_open:
            raise RunAlreadyClosedError
        return cls(
            run_id=run.id,
            tenant_id=run.tenant_id,
            unit_id=run.unit_id,
            courier_id=run.courier_id,
            fingerprint=fingerprint,
            issued_at=at,
        )

    def is_for(self, run: DeliveryRun) -> bool:
        """`True` se é desta saída e do entregador que ela tem agora."""
        return (self.run_id, self.courier_id) == (run.id, run.courier_id)

    def opens(self, run: DeliveryRun) -> bool:
        """`True` se quem tem o link vê a saída: ele é dela, e ela não encerrou."""
        return self.is_for(run) and run.status.is_open
