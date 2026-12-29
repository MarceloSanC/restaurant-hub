"""Fake in-memory de `PosProductReader`: os produtos do PDV por restaurante."""

from dataclasses import dataclass, field

from restaurant_hub.features.catalog.application.ports.out.pos_product_reader import (
    PosProduct,
    PosProductReader,
)
from restaurant_hub.features.catalog.domain.value_objects.identifiers import TenantId


@dataclass
class InMemoryPosProductReader:
    """O PDV em memória; `failure`, se houver, é levantada por toda leitura."""

    products: dict[TenantId, tuple[PosProduct, ...]] = field(default_factory=dict)
    failure: Exception | None = None
    calls: list[TenantId] = field(default_factory=list)

    def list_products(self, tenant_id: TenantId) -> tuple[PosProduct, ...]:
        self.calls.append(tenant_id)
        if self.failure is not None:
            raise self.failure
        return self.products.get(tenant_id, ())


_conforms: PosProductReader = InMemoryPosProductReader()
