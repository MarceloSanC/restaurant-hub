"""Fake in-memory de `ShopLinkRepository`; obedece L-SL1 a L-SL5 (suíte de contrato)."""

from restaurant_hub.features.pos.application.errors import ShopAlreadyLinkedError
from restaurant_hub.features.pos.application.ports.out.shop_link_repository import (
    LinkedUnit,
    ShopLink,
    ShopLinkRepository,
)
from restaurant_hub.features.pos.domain.value_objects.identifiers import TenantId, UnitId


class InMemoryShopLinkRepository:
    """As ligações em memória, por restaurante e unidade."""

    def __init__(self) -> None:
        self.stored: dict[tuple[TenantId, UnitId], ShopLink] = {}

    def save(self, tenant_id: TenantId, link: ShopLink) -> None:
        for (tenant, unit), other in self.stored.items():
            if tenant == tenant_id and unit != link.unit_id and other.shop_id == link.shop_id:
                raise ShopAlreadyLinkedError
        self.stored[tenant_id, link.unit_id] = link

    def find_link(self, tenant_id: TenantId, unit_id: UnitId) -> ShopLink | None:
        return self.stored.get((tenant_id, unit_id))

    def list_links(self, tenant_id: TenantId) -> tuple[ShopLink, ...]:
        mine = [link for (tenant, _), link in self.stored.items() if tenant == tenant_id]
        return tuple(sorted(mine, key=lambda link: link.unit_id))

    def list_linked_units(self) -> tuple[LinkedUnit, ...]:
        return tuple(LinkedUnit(*address) for address in sorted(self.stored))

    def delete(self, tenant_id: TenantId, unit_id: UnitId) -> None:
        self.stored.pop((tenant_id, unit_id), None)


_conforms: ShopLinkRepository = InMemoryShopLinkRepository()
