"""Queries do BC ordering."""

from dataclasses import dataclass

from restaurant_hub.features.ordering.application.dtos.commands import TableCredential
from restaurant_hub.features.ordering.application.ports.out.access_guard import Actor
from restaurant_hub.features.ordering.domain.value_objects.identifiers import (
    TableServiceId,
    TenantId,
    UnitId,
)


@dataclass(frozen=True)
class ListTablesQuery:
    """As mesas da unidade, com o atendimento aberto de cada uma."""

    actor: Actor
    tenant_id: TenantId
    unit_id: UnitId


@dataclass(frozen=True)
class GetTableServiceQuery:
    """Um atendimento com os seus pedidos e o total da conta."""

    actor: Actor
    tenant_id: TenantId
    unit_id: UnitId
    service_id: TableServiceId


@dataclass(frozen=True)
class ListKitchenQueueQuery:
    """Os pedidos por entregar da unidade."""

    actor: Actor
    tenant_id: TenantId
    unit_id: UnitId


@dataclass(frozen=True)
class GetCustomerMenuQuery:
    """O cardápio da unidade da mesa, para o cliente."""

    credential: TableCredential


@dataclass(frozen=True)
class GetCustomerOrdersQuery:
    """Os pedidos do atendimento aberto na mesa, para o cliente."""

    credential: TableCredential


@dataclass(frozen=True)
class GetTillSendingQuery:
    """Se os pedidos de mesa da unidade vão sozinhos ao caixa."""

    actor: Actor
    tenant_id: TenantId
    unit_id: UnitId


@dataclass(frozen=True)
class ListTillOrdersQuery:
    """O que a equipe tem de ver ou fazer no caixa da unidade."""

    actor: Actor
    tenant_id: TenantId
    unit_id: UnitId
