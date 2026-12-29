"""Commands do BC delivery. `actor` e todo dado pessoal ficam fora do `repr` (ADR 12.1.0002)."""

from dataclasses import dataclass, field
from decimal import Decimal

from restaurant_hub.features.delivery.application.ports.out.access_guard import Actor
from restaurant_hub.features.delivery.domain.value_objects.delivery_status import (
    NotDeliveredReason,
)
from restaurant_hub.features.delivery.domain.value_objects.identifiers import (
    CourierId,
    DeliveryId,
    RunId,
    TenantId,
    UnitId,
)


@dataclass(frozen=True)
class CreateCourierCommand:
    """Cadastra um entregador, que nasce ativo; `request_key` faz o envio repetido não repetir."""

    actor: Actor = field(repr=False)
    tenant_id: TenantId
    unit_id: UnitId
    name: str = field(repr=False)
    phone: str = field(repr=False)
    request_key: str | None = None


@dataclass(frozen=True)
class UpdateCourierCommand:
    """Substitui o cadastro inteiro sobre a versão vista; é também como se desativa e reativa."""

    actor: Actor = field(repr=False)
    tenant_id: TenantId
    unit_id: UnitId
    courier_id: CourierId
    name: str = field(repr=False)
    phone: str = field(repr=False)
    active: bool
    expected_version: int


@dataclass(frozen=True)
class DeliveryDetails:
    """O que se digita numa entrega, ao criar e ao corrigir."""

    customer_name: str = field(repr=False)
    address: str = field(repr=False)
    customer_phone: str | None = field(repr=False)
    amount_due: Decimal
    note: str | None = field(repr=False)


@dataclass(frozen=True)
class CreateDeliveryCommand:
    """Digita uma entrega, que nasce pendente; `request_key`, como no entregador."""

    actor: Actor = field(repr=False)
    tenant_id: TenantId
    unit_id: UnitId
    details: DeliveryDetails
    request_key: str | None = None


@dataclass(frozen=True)
class UpdateDeliveryCommand:
    """Corrige os dados de uma entrega não encerrada, sobre a versão vista."""

    actor: Actor = field(repr=False)
    tenant_id: TenantId
    unit_id: UnitId
    delivery_id: DeliveryId
    details: DeliveryDetails
    expected_version: int


@dataclass(frozen=True)
class DispatchDeliveryCommand:
    """Pendente → em rota, com o entregador."""

    actor: Actor = field(repr=False)
    tenant_id: TenantId
    unit_id: UnitId
    delivery_id: DeliveryId
    courier_id: CourierId
    expected_version: int


@dataclass(frozen=True)
class CompleteDeliveryCommand:
    """Em rota → entregue."""

    actor: Actor = field(repr=False)
    tenant_id: TenantId
    unit_id: UnitId
    delivery_id: DeliveryId
    expected_version: int


@dataclass(frozen=True)
class FailDeliveryCommand:
    """Pendente ou em rota → não entregue, com o motivo."""

    actor: Actor = field(repr=False)
    tenant_id: TenantId
    unit_id: UnitId
    delivery_id: DeliveryId
    reason: NotDeliveredReason
    expected_version: int


@dataclass(frozen=True)
class PlannedStop:
    """Uma entrega a levar, na versão que a pessoa viu."""

    delivery_id: DeliveryId
    expected_version: int


@dataclass(frozen=True)
class CreateRunCommand:
    """Abre uma saída em montagem, com as entregas na ordem das paradas."""

    actor: Actor = field(repr=False)
    tenant_id: TenantId
    unit_id: UnitId
    courier_id: CourierId
    stops: tuple[PlannedStop, ...]


@dataclass(frozen=True)
class UpdateRunCommand:
    """Substitui o entregador e as paradas: é como se reordena, inclui e retira."""

    actor: Actor = field(repr=False)
    tenant_id: TenantId
    unit_id: UnitId
    run_id: RunId
    courier_id: CourierId
    stops: tuple[PlannedStop, ...]
    expected_version: int


@dataclass(frozen=True)
class DepartRunCommand:
    """A saída sai, e as entregas dela ficam em rota."""

    actor: Actor = field(repr=False)
    tenant_id: TenantId
    unit_id: UnitId
    run_id: RunId
    expected_version: int


@dataclass(frozen=True)
class CancelRunCommand:
    """Desiste de uma saída em montagem; as entregas ficam pendentes."""

    actor: Actor = field(repr=False)
    tenant_id: TenantId
    unit_id: UnitId
    run_id: RunId
    expected_version: int


@dataclass(frozen=True)
class RecordStopOutcomeCommand:
    """O desfecho de uma parada: entregue, ou não entregue quando há `reason`."""

    actor: Actor = field(repr=False)
    tenant_id: TenantId
    unit_id: UnitId
    run_id: RunId
    delivery_id: DeliveryId
    reason: NotDeliveredReason | None


@dataclass(frozen=True)
class IssueCourierLinkCommand:
    """Gera o link do entregador da saída, no lugar do que houver."""

    actor: Actor = field(repr=False)
    tenant_id: TenantId
    unit_id: UnitId
    run_id: RunId


@dataclass(frozen=True)
class RevokeCourierLinkCommand:
    """O link da saída deixa de valer."""

    actor: Actor = field(repr=False)
    tenant_id: TenantId
    unit_id: UnitId
    run_id: RunId


@dataclass(frozen=True)
class CourierCredential:
    """O que o entregador sem login apresenta: o valor do link, e de onde veio a requisição."""

    token: str = field(repr=False)
    origin: str


@dataclass(frozen=True)
class RecordCourierOutcomeCommand:
    """O desfecho de uma parada, pelo link: não entregue quando há `reason`."""

    credential: CourierCredential
    delivery_id: DeliveryId
    reason: NotDeliveredReason | None
