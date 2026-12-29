"""A porta de entrada do entregador, que não tem login: do link à saída (ADR 12.4.0001).

É a primeira instrução dos use cases dele, no lugar do `AccessGuard` dos da equipe. O restaurante, a
unidade e a saída saem do link gravado, nunca do pedido.
"""

from dataclasses import dataclass

from restaurant_hub.features.delivery.application.dtos.commands import CourierCredential
from restaurant_hub.features.delivery.application.errors import (
    CourierLinkNotAvailableError,
    TooManyRequestsError,
)
from restaurant_hub.features.delivery.application.ports.out.courier_link_issuer import (
    CourierLinkIssuer,
)
from restaurant_hub.features.delivery.application.ports.out.courier_link_repository import (
    CourierLinkRepository,
)
from restaurant_hub.features.delivery.application.ports.out.delivery_run_repository import (
    DeliveryRunRepository,
)
from restaurant_hub.features.delivery.domain.entities.delivery_run import DeliveryRun
from restaurant_hub.features.delivery.domain.value_objects.run_status import RunStatus
from restaurant_hub.shared.application.ports.out.request_limiter import RequestLimiter


@dataclass(frozen=True)
class CourierLimits:
    """Quantas requisições sem login cabem num minuto; os números vêm da configuração.

    Attributes:
        per_origin: de um mesmo endereço de rede, que a operadora de celular divide entre clientes,
            só com link que vale.
        refused_per_origin: do mesmo endereço, com link que não vale.
        per_run: do link de uma mesma saída.
    """

    per_origin: int
    refused_per_origin: int
    per_run: int


class CourierAccess:
    """Resolve o link e conta a requisição pelo que ele abriu."""

    def __init__(
        self,
        links: CourierLinkRepository,
        runs: DeliveryRunRepository,
        issuer: CourierLinkIssuer,
        limiter: RequestLimiter,
        limits: CourierLimits,
    ) -> None:
        self._links = links
        self._runs = runs
        self._issuer = issuer
        self._limiter = limiter
        self._limits = limits

    def admit(self, credential: CourierCredential, *, settling: bool = False) -> DeliveryRun:
        """A saída do link, se ele vale agora.

        O link que não vale gasta um limite só dele, contado por origem e nunca por link: quem
        sorteia na rede da operadora não para os entregadores dela (issue #440). A saída é contada
        antes da origem, para que a insistência num link também não gaste o limite dos outros.

        Com `settling`, a saída **encerrada** também passa: o reenvio do último desfecho chega
        depois de ele a ter encerrado. Quem chama só pode responder a esse reenvio.

        Raises:
            TooManyRequestsError: a origem ou a saída passou do limite do minuto.
            CourierLinkNotAvailableError: link inventado, trocado, revogado, de outro entregador ou
                de saída encerrada ou cancelada. Um erro só, sem dizer qual.
        """
        run = self._run_of(credential.token)
        if run is None or not (
            run.status.is_open or (settling and run.status is RunStatus.FINISHED)
        ):
            self._count(f"refused:{credential.origin}", self._limits.refused_per_origin)
            raise CourierLinkNotAvailableError
        self._count(f"run:{run.id}", self._limits.per_run)
        self._count(f"origin:{credential.origin}", self._limits.per_origin)
        return run

    def _run_of(self, token: str) -> DeliveryRun | None:
        link = self._links.find_by_fingerprint(self._issuer.fingerprint(token))
        if link is None:
            return None
        run = self._runs.find_by_id(link.tenant_id, link.unit_id, link.run_id)
        return run if run is not None and link.is_for(run) else None

    def _count(self, key: str, limit: int) -> None:
        retry_after = self._limiter.hit(key, limit=limit)
        if retry_after is not None:
            raise TooManyRequestsError(retry_after)
