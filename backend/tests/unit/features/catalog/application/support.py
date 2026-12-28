"""O mundo dos testes de catalog: os use cases reais sobre os fakes, com um dono emitido."""

from dataclasses import dataclass, field
from uuid import UUID

from restaurant_hub.features.catalog.application.dtos.commands import (
    CreateProductCommand,
    UpdateProductCommand,
)
from restaurant_hub.features.catalog.application.dtos.queries import ListProductsQuery
from restaurant_hub.features.catalog.application.dtos.results import ProductResult
from restaurant_hub.features.catalog.application.ports.out.access_guard import (
    PERMISSION_MANAGE_PRODUCTS,
)
from restaurant_hub.features.catalog.application.use_cases.create_product import (
    CreateProductUseCase,
)
from restaurant_hub.features.catalog.application.use_cases.list_products import (
    ListProductsUseCase,
)
from restaurant_hub.features.catalog.application.use_cases.update_product import (
    UpdateProductUseCase,
)
from restaurant_hub.features.catalog.domain.value_objects.identifiers import ProductId, TenantId
from tests.fakes.features.catalog.in_memory_access_guard import FakeActor, InMemoryAccessGuard
from tests.fakes.features.catalog.in_memory_product_repository import InMemoryProductRepository

T1 = TenantId("t1")
T2 = TenantId("t2")


class SequentialIds:
    """`IdGenerator` determinístico: 1, 2, 3…, e quantos já gerou."""

    def __init__(self) -> None:
        self.generated = 0

    def next_id(self) -> UUID:
        self.generated += 1
        return UUID(int=self.generated)


@dataclass
class World:
    """Fakes e os três use cases montados sobre eles; dono de t1 e dono de t2 emitidos."""

    products: InMemoryProductRepository = field(default_factory=InMemoryProductRepository)
    guard: InMemoryAccessGuard = field(default_factory=InMemoryAccessGuard)
    ids: SequentialIds = field(default_factory=SequentialIds)

    def __post_init__(self) -> None:
        self.owner = self.guard.issue("dono-1", T1)
        self.other_owner = self.guard.issue("dono-2", T2)
        self.guard.grant_tenant(PERMISSION_MANAGE_PRODUCTS, tenant_id=T1)
        self.guard.grant_tenant(PERMISSION_MANAGE_PRODUCTS, tenant_id=T2)
        self.create = CreateProductUseCase(self.products, self.guard, self.ids)
        self.list = ListProductsUseCase(self.products, self.guard)
        self.update = UpdateProductUseCase(self.products, self.guard)

    def created(
        self,
        name: str,
        *,
        group: str | None = None,
        pos_code: str | None = None,
        by: FakeActor | None = None,
    ) -> ProductResult:
        """Cadastra pelo use case, como o dono de t1 (ou `by`)."""
        actor = by or self.owner
        assert actor.tenant_id is not None
        return self.create.execute(
            CreateProductCommand(actor, TenantId(actor.tenant_id), name, group, pos_code)
        )

    def names(self, *, include_inactive: bool = False) -> list[str]:
        """Os nomes listados do restaurante t1."""
        page = self.list.execute(
            ListProductsQuery(self.owner, T1, include_inactive=include_inactive)
        )
        return [product.name for product in page.products]


def edit_of(
    world: World,
    product: ProductResult,
    *,
    active: bool | None = None,
    pos_code: str | None = None,
    expected_version: int | None = None,
) -> UpdateProductCommand:
    """O command que regrava o produto como está, trocando o que foi pedido."""
    return UpdateProductCommand(
        actor=world.owner,
        tenant_id=T1,
        product_id=ProductId(product.id),
        name=product.name,
        group=product.group,
        pos_code=pos_code if pos_code is not None else product.pos_code,
        active=product.active if active is None else active,
        expected_version=product.version if expected_version is None else expected_version,
    )
