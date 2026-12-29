"""O ambiente dos use cases de inventory sobre os fakes."""

from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

from restaurant_hub.features.catalog.application.facade import CatalogReadFacade
from restaurant_hub.features.catalog.domain.entities.product import Product
from restaurant_hub.features.catalog.domain.value_objects.identifiers import (
    ProductId as CatalogProductId,
)
from restaurant_hub.features.catalog.domain.value_objects.identifiers import (
    TenantId as CatalogTenantId,
)
from restaurant_hub.features.catalog.domain.value_objects.pos_code import PosCode
from restaurant_hub.features.inventory.adapters.out.catalog.local_product_read_adapter import (
    LocalProductReadAdapter,
)
from restaurant_hub.features.inventory.adapters.out.nfe.xml_invoice_reader import XmlInvoiceReader
from restaurant_hub.features.inventory.adapters.out.pos.local_sales_read_adapter import (
    LocalSalesReadAdapter,
)
from restaurant_hub.features.inventory.application.ports.out.access_guard import (
    PERMISSION_MANAGE_PRODUCTS,
    PERMISSION_MANAGE_STOCK,
    PERMISSION_MANAGE_TENANT,
)
from restaurant_hub.features.inventory.application.use_cases._replenishment_notice import (
    ReplenishmentNotifier,
)
from restaurant_hub.features.inventory.application.use_cases.clear_reorder_point import (
    ClearReorderPointUseCase,
)
from restaurant_hub.features.inventory.application.use_cases.create_ingredient import (
    CreateIngredientUseCase,
)
from restaurant_hub.features.inventory.application.use_cases.delete_ingredient import (
    DeleteIngredientUseCase,
)
from restaurant_hub.features.inventory.application.use_cases.deplete_sales_day import (
    DepleteSalesDayUseCase,
)
from restaurant_hub.features.inventory.application.use_cases.get_recipe import GetRecipeUseCase
from restaurant_hub.features.inventory.application.use_cases.get_sales_depletion import (
    GetSalesDepletionUseCase,
)
from restaurant_hub.features.inventory.application.use_cases.get_stock_alert import (
    GetStockAlertUseCase,
)
from restaurant_hub.features.inventory.application.use_cases.link_supplier_item import (
    LinkSupplierItemUseCase,
)
from restaurant_hub.features.inventory.application.use_cases.list_invoices import (
    ListInvoicesUseCase,
)
from restaurant_hub.features.inventory.application.use_cases.list_products_without_recipe import (
    ListProductsWithoutRecipeUseCase,
)
from restaurant_hub.features.inventory.application.use_cases.list_reorder_points import (
    ListReorderPointsUseCase,
)
from restaurant_hub.features.inventory.application.use_cases.list_stock import ListStockUseCase
from restaurant_hub.features.inventory.application.use_cases.list_stock_entries import (
    ListStockEntriesUseCase,
)
from restaurant_hub.features.inventory.application.use_cases.preview_invoice import (
    PreviewInvoiceUseCase,
)
from restaurant_hub.features.inventory.application.use_cases.receive_invoice import (
    ReceiveInvoiceUseCase,
)
from restaurant_hub.features.inventory.application.use_cases.record_count import (
    RecordCountUseCase,
)
from restaurant_hub.features.inventory.application.use_cases.record_loss import RecordLossUseCase
from restaurant_hub.features.inventory.application.use_cases.record_receipt import (
    RecordReceiptUseCase,
)
from restaurant_hub.features.inventory.application.use_cases.rename_ingredient import (
    RenameIngredientUseCase,
)
from restaurant_hub.features.inventory.application.use_cases.reverse_entry import (
    ReverseEntryUseCase,
)
from restaurant_hub.features.inventory.application.use_cases.reverse_invoice import (
    ReverseInvoiceUseCase,
)
from restaurant_hub.features.inventory.application.use_cases.save_recipe import SaveRecipeUseCase
from restaurant_hub.features.inventory.application.use_cases.set_not_stock import (
    SetNotStockUseCase,
)
from restaurant_hub.features.inventory.application.use_cases.set_reorder_point import (
    SetReorderPointUseCase,
)
from restaurant_hub.features.inventory.application.use_cases.set_stock_alert import (
    SetStockAlertUseCase,
)
from restaurant_hub.features.inventory.domain.entities.ingredient import Ingredient
from restaurant_hub.features.inventory.domain.value_objects.identifiers import (
    IngredientId,
    ProductId,
    TenantId,
    UnitId,
)
from restaurant_hub.features.inventory.domain.value_objects.measure import Measure
from restaurant_hub.features.pos.application.facade import SalesReadFacade
from restaurant_hub.features.pos.domain.entities.sales_day import SalesDay, SalesSource
from restaurant_hub.features.pos.domain.value_objects.identifiers import TenantId as PosTenantId
from restaurant_hub.features.pos.domain.value_objects.identifiers import UnitId as PosUnitId
from restaurant_hub.features.pos.domain.value_objects.sold_product import (
    Money,
    ProductCode,
    ProductName,
    SoldProduct,
    SoldQuantity,
)
from tests.fakes.features.catalog.in_memory_menu_repository import InMemoryMenuRepository
from tests.fakes.features.catalog.in_memory_product_repository import InMemoryProductRepository
from tests.fakes.features.inventory.in_memory_access_guard import InMemoryAccessGuard
from tests.fakes.features.inventory.in_memory_alert_audience_directory import (
    InMemoryAlertAudienceDirectory,
)
from tests.fakes.features.inventory.in_memory_author_names import InMemoryAuthorNames
from tests.fakes.features.inventory.in_memory_ingredient_repository import (
    InMemoryIngredientRepository,
)
from tests.fakes.features.inventory.in_memory_invoice_repository import InMemoryInvoiceRepository
from tests.fakes.features.inventory.in_memory_recipe_repository import (
    InMemoryRecipeRepository,
)
from tests.fakes.features.inventory.in_memory_reorder_point_repository import (
    InMemoryReorderPointRepository,
)
from tests.fakes.features.inventory.in_memory_sales_depletion_repository import (
    InMemorySalesDepletionRepository,
)
from tests.fakes.features.inventory.in_memory_stock_alert_repository import (
    InMemoryStockAlertRepository,
)
from tests.fakes.features.inventory.in_memory_stock_entry_repository import (
    InMemoryStockEntryRepository,
)
from tests.fakes.features.inventory.in_memory_supplier_item_link_repository import (
    InMemorySupplierItemLinkRepository,
)
from tests.fakes.features.inventory.in_memory_unit_timezones import InMemoryUnitTimezones
from tests.fakes.features.pos.in_memory_sales_day_repository import InMemorySalesDayRepository
from tests.fakes.shared.fake_clock import FakeClock
from tests.fakes.shared.fake_id_generator import FakeIdGenerator
from tests.fakes.shared.recording_email_sender import RecordingEmailSender

T1, U1, I1 = TenantId("t1"), UnitId("u1"), IngredientId("i1")
P1 = ProductId("p1")
NOW = datetime(2026, 12, 28, 9, tzinfo=UTC)
# O dia de venda dos testes; em São Paulo ele acaba às 08:00 UTC de `NOW`, uma hora antes.
DAY = date(2026, 12, 27)


@dataclass
class World:
    """Os fakes, com o tomate em kg e a moqueca cadastrados, e o gerente autorizado em `u1`.

    O produto vem pelo adapter real, sobre a fachada de catalog e o fake do repositório dela.
    """

    guard: InMemoryAccessGuard = field(default_factory=InMemoryAccessGuard)
    ingredients: InMemoryIngredientRepository = field(default_factory=InMemoryIngredientRepository)
    clock: FakeClock = field(default_factory=lambda: FakeClock(NOW))
    ids: FakeIdGenerator = field(default_factory=FakeIdGenerator)
    authors: InMemoryAuthorNames = field(default_factory=InMemoryAuthorNames)
    actor: Any = None

    def __post_init__(self) -> None:
        # O aviso de reposição ouve o livro, como no composition root (Stage 9.7).
        self.points = InMemoryReorderPointRepository(self.ingredients)
        self.alerts = InMemoryStockAlertRepository()
        self.audience = InMemoryAlertAudienceDirectory()
        self.audience.add_unit(T1, U1, "Filial Centro", {"ana": "ana@cantina.com"})
        self.inbox = RecordingEmailSender()
        self.notifier = ReplenishmentNotifier(
            self.points, self.alerts, self.ingredients, self.audience, self.inbox
        )
        self.entries = InMemoryStockEntryRepository(
            self.ingredients, self.notifier.entries_recorded
        )
        self.invoices = InMemoryInvoiceRepository(self.ingredients, self.entries)
        self.links = InMemorySupplierItemLinkRepository(self.ingredients)
        self.recipes = InMemoryRecipeRepository(self.ingredients)
        self.depletions = InMemorySalesDepletionRepository(self.ingredients, self.entries)
        self.timezones = InMemoryUnitTimezones({(T1, U1): ZoneInfo("America/Sao_Paulo")})
        self.pos = InMemorySalesDayRepository()
        self.sales = LocalSalesReadAdapter(SalesReadFacade(self.pos))
        self.catalog = InMemoryProductRepository()
        self.products = LocalProductReadAdapter(
            CatalogReadFacade(self.catalog, InMemoryMenuRepository(self.catalog))
        )
        self.add_product(P1, "Moqueca")
        self.actor = self.guard.issue("ana", T1)
        self.guard.grant(PERMISSION_MANAGE_STOCK, tenant_id=T1, unit_id=U1)
        self.guard.grant_tenant(PERMISSION_MANAGE_TENANT, tenant_id=T1)
        self.guard.grant_tenant(PERMISSION_MANAGE_PRODUCTS, tenant_id=T1)
        self.ingredients.add(Ingredient(I1, T1, "Tomate", Measure.KILOGRAM))

    def add_product(
        self,
        id_: str,
        name: str,
        *,
        active: bool = True,
        tenant: TenantId = T1,
        code: str | None = None,
    ) -> None:
        """Cadastra um produto em catalog; `code` é o código dele no PDV."""
        pos_code = None if code is None else PosCode(code)
        self.catalog.add(
            Product(
                CatalogProductId(id_),
                CatalogTenantId(tenant),
                name,
                active=active,
                pos_code=pos_code,
            )
        )

    def import_sales(self, *items: tuple[str, str], unit: UnitId = U1, day: date = DAY) -> None:
        """Grava em pos a venda do dia, com os pares (código, quantidade), no instante atual."""
        products = tuple(
            SoldProduct(
                ProductCode(code),
                ProductName(f"Prato {code}"),
                SoldQuantity(Decimal(quantity)),
                Money(Decimal(10)),
            )
            for code, quantity in items
        )
        self.pos.replace_days(
            PosTenantId(T1),
            PosUnitId(unit),
            [SalesDay(day, SalesSource.FILE, "ana", self.clock.now(), products)],
        )

    def use_cases(self) -> dict[str, Any]:
        """Todos os use cases do BC, pelo nome do módulo."""
        ing, ent, clock, guard = self.ingredients, self.entries, self.clock, self.guard
        # O leitor é o de verdade: é puro, e um fake dele só repetiria o XML fictício.
        reader, inv, links = XmlInvoiceReader(), self.invoices, self.links
        rec, products = self.recipes, self.products
        sales_day = (self.sales, products, rec, ing, self.timezones, self.depletions)
        return {
            "create_ingredient": CreateIngredientUseCase(ing, self.ids, guard),
            "delete_ingredient": DeleteIngredientUseCase(ing, products, guard),
            "deplete_sales_day": DepleteSalesDayUseCase(*sales_day, clock, guard),
            "get_sales_depletion": GetSalesDepletionUseCase(*sales_day, self.authors, clock, guard),
            "get_recipe": GetRecipeUseCase(rec, ing, products, guard),
            "link_supplier_item": LinkSupplierItemUseCase(links, ing, guard),
            "list_invoices": ListInvoicesUseCase(inv, self.authors, guard),
            "list_products_without_recipe": ListProductsWithoutRecipeUseCase(rec, products, guard),
            "list_stock": ListStockUseCase(ing, ent, guard),
            "list_stock_entries": ListStockEntriesUseCase(ing, ent, self.authors, guard),
            "preview_invoice": PreviewInvoiceUseCase(reader, inv, links, ing, guard),
            "receive_invoice": ReceiveInvoiceUseCase(
                reader, inv, links, ing, self.ids, clock, guard
            ),
            "record_count": RecordCountUseCase(ing, ent, clock, guard),
            "record_loss": RecordLossUseCase(ing, ent, clock, guard),
            "record_receipt": RecordReceiptUseCase(ing, ent, clock, guard),
            "rename_ingredient": RenameIngredientUseCase(ing, guard),
            "reverse_entry": ReverseEntryUseCase(ing, ent, clock, guard),
            "reverse_invoice": ReverseInvoiceUseCase(inv, clock, guard),
            "save_recipe": SaveRecipeUseCase(rec, ing, products, guard),
            "set_not_stock": SetNotStockUseCase(links, guard),
            "clear_reorder_point": ClearReorderPointUseCase(self.points, ing, guard),
            "get_stock_alert": GetStockAlertUseCase(self.alerts, guard),
            "list_reorder_points": ListReorderPointsUseCase(self.points, ing, ent, guard),
            "set_reorder_point": SetReorderPointUseCase(self.points, ing, ent, guard),
            "set_stock_alert": SetStockAlertUseCase(self.alerts, guard),
        }
