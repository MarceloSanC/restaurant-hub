"""Queries do BC pos."""

from dataclasses import dataclass
from datetime import date

from restaurant_hub.features.pos.application.ports.out.access_guard import Actor
from restaurant_hub.features.pos.domain.value_objects.identifiers import TenantId, UnitId


@dataclass(frozen=True)
class ReadSalesDayQuery:
    """A venda de um dia da unidade, por produto."""

    actor: Actor
    tenant_id: TenantId
    unit_id: UnitId
    day: date


@dataclass(frozen=True)
class ReadSalesMonthQuery:
    """Os totais do mês da unidade.

    Attributes:
        month: qualquer dia do mês pedido.
    """

    actor: Actor
    tenant_id: TenantId
    unit_id: UnitId
    month: date
