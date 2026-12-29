"""Queries da nota de compra (Stage 9.4)."""

from dataclasses import dataclass

from restaurant_hub.features.inventory.application.ports.out.access_guard import Actor
from restaurant_hub.features.inventory.domain.value_objects.identifiers import TenantId, UnitId
from restaurant_hub.features.inventory.domain.value_objects.invoice_origin import InvoiceId


@dataclass(frozen=True)
class PreviewInvoiceQuery:
    """O que a nota contida em `content` faria no estoque da unidade."""

    actor: Actor
    tenant_id: TenantId
    unit_id: UnitId
    content: bytes


@dataclass(frozen=True)
class ListInvoicesQuery:
    """As notas recebidas na unidade, da mais recente para a mais antiga.

    Attributes:
        before: só as que vêm depois desta na lista (a página seguinte); `None` é a primeira.
        limit: quantas, de 1 a 200.
    """

    actor: Actor
    tenant_id: TenantId
    unit_id: UnitId
    before: InvoiceId | None
    limit: int
