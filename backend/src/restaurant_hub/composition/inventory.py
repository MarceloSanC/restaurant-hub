"""A montagem de inventory: o estoque de insumos, da nota de compra à baixa pela venda."""

from dataclasses import dataclass

from restaurant_hub.composition.common import Common, IdentityFacades, ModuleHttp
from restaurant_hub.features.catalog.application.facade import CatalogReadFacade
from restaurant_hub.features.inventory.adapters.inbound.http import (
    dependencies,
    error_handlers,
    invoices_router,
    replenishment_router,
    router,
    sales_depletions_router,
)
from restaurant_hub.features.inventory.adapters.out.catalog.local_product_read_adapter import (
    LocalProductReadAdapter,
)
from restaurant_hub.features.inventory.adapters.out.identity.local_access_guard import (
    LocalAccessGuard,
)
from restaurant_hub.features.inventory.adapters.out.identity.local_alert_audience import (
    LocalAlertAudienceDirectory,
)
from restaurant_hub.features.inventory.adapters.out.identity.local_author_names import (
    LocalAuthorNames,
)
from restaurant_hub.features.inventory.adapters.out.identity.local_unit_timezone_reader import (
    LocalUnitTimezoneReader,
)
from restaurant_hub.features.inventory.adapters.out.nfe.xml_invoice_reader import XmlInvoiceReader
from restaurant_hub.features.inventory.adapters.out.pos.local_sales_read_adapter import (
    LocalSalesReadAdapter,
)
from restaurant_hub.features.inventory.adapters.out.postgres.ingredient_repository import (
    PostgresIngredientRepository,
)
from restaurant_hub.features.inventory.adapters.out.postgres.invoice_repository import (
    PostgresInvoiceRepository,
)
from restaurant_hub.features.inventory.adapters.out.postgres.recipe_repository import (
    PostgresRecipeRepository,
)
from restaurant_hub.features.inventory.adapters.out.postgres.reorder_point_repository import (
    PostgresReorderPointRepository,
)
from restaurant_hub.features.inventory.adapters.out.postgres.sales_depletion_repository import (
    PostgresSalesDepletionRepository,
)
from restaurant_hub.features.inventory.adapters.out.postgres.stock_alert_repository import (
    PostgresStockAlertRepository,
)
from restaurant_hub.features.inventory.adapters.out.postgres.stock_entry_repository import (
    PostgresStockEntryRepository,
)
from restaurant_hub.features.inventory.adapters.out.postgres.supplier_item_link_repository import (
    PostgresSupplierItemLinkRepository,
)
from restaurant_hub.features.inventory.application.ports.out.access_guard import AccessGuard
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
from restaurant_hub.features.inventory.application.use_cases.record_count import RecordCountUseCase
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
from restaurant_hub.features.inventory.application.use_cases.set_not_stock import SetNotStockUseCase
from restaurant_hub.features.inventory.application.use_cases.set_reorder_point import (
    SetReorderPointUseCase,
)
from restaurant_hub.features.inventory.application.use_cases.set_stock_alert import (
    SetStockAlertUseCase,
)
from restaurant_hub.features.pos.application.facade import SalesReadFacade


@dataclass
class InventoryDependencies:
    """Os use cases de inventory e o guard das rotas."""

    create_ingredient: CreateIngredientUseCase
    delete_ingredient: DeleteIngredientUseCase
    list_stock: ListStockUseCase
    list_stock_entries: ListStockEntriesUseCase
    record_count: RecordCountUseCase
    record_loss: RecordLossUseCase
    record_receipt: RecordReceiptUseCase
    rename_ingredient: RenameIngredientUseCase
    reverse_entry: ReverseEntryUseCase
    # Stage 9.5: a ficha técnica.
    get_recipe: GetRecipeUseCase
    list_products_without_recipe: ListProductsWithoutRecipeUseCase
    save_recipe: SaveRecipeUseCase
    # Anotado com o port, como o guard dos outros módulos: é o consumido pela borda.
    access_guard: AccessGuard
    # Stage 9.4: a nota de compra.
    link_supplier_item: LinkSupplierItemUseCase
    list_invoices: ListInvoicesUseCase
    preview_invoice: PreviewInvoiceUseCase
    receive_invoice: ReceiveInvoiceUseCase
    reverse_invoice: ReverseInvoiceUseCase
    # Issue #445 — o item da nota que não é estoque.
    set_not_stock: SetNotStockUseCase
    # Stage 9.6: a baixa pela venda do dia.
    deplete_sales_day: DepleteSalesDayUseCase
    get_sales_depletion: GetSalesDepletionUseCase
    # Stage 9.7: o ponto de reposição e o aviso.
    clear_reorder_point: ClearReorderPointUseCase
    get_stock_alert: GetStockAlertUseCase
    list_reorder_points: ListReorderPointsUseCase
    set_reorder_point: SetReorderPointUseCase
    set_stock_alert: SetStockAlertUseCase


def wire_inventory(
    common: Common,
    identity: IdentityFacades,
    *,
    catalog: CatalogReadFacade,
    pos_sales: SalesReadFacade,
) -> InventoryDependencies:
    """Monta inventory, que lê o produto da fachada de catalog e a venda da fachada de pos."""
    ingredients = PostgresIngredientRepository(common.engine)
    points = PostgresReorderPointRepository(common.engine)
    alerts = PostgresStockAlertRepository(common.engine)
    # O aviso de reposição ouve todo repositório que lança no livro (L-SE7).
    notifier = ReplenishmentNotifier(
        points=points,
        alerts=alerts,
        ingredients=ingredients,
        audience=LocalAlertAudienceDirectory(identity.audience),
        email_sender=common.email_sender,
    )
    entries = PostgresStockEntryRepository(common.engine, notifier.entries_recorded)
    invoices = PostgresInvoiceRepository(common.engine, notifier.entries_recorded)
    depletions = PostgresSalesDepletionRepository(common.engine, notifier.entries_recorded)
    recipes = PostgresRecipeRepository(common.engine)
    links = PostgresSupplierItemLinkRepository(common.engine)
    invoice_reader = XmlInvoiceReader()
    products = LocalProductReadAdapter(catalog)
    sales = LocalSalesReadAdapter(pos_sales)
    timezones = LocalUnitTimezoneReader(identity.units)
    authors = LocalAuthorNames(identity.account_names)
    access_guard = LocalAccessGuard(
        access=identity.access, authenticate_request=identity.authenticate_request
    )
    return InventoryDependencies(
        create_ingredient=CreateIngredientUseCase(
            ingredients=ingredients,
            ids=common.id_generator,
            guard=access_guard,
        ),
        delete_ingredient=DeleteIngredientUseCase(
            ingredients=ingredients,
            products=products,
            guard=access_guard,
        ),
        list_stock=ListStockUseCase(
            ingredients=ingredients,
            entries=entries,
            guard=access_guard,
        ),
        list_stock_entries=ListStockEntriesUseCase(
            ingredients=ingredients,
            entries=entries,
            authors=authors,
            guard=access_guard,
        ),
        record_count=RecordCountUseCase(
            ingredients=ingredients,
            entries=entries,
            clock=common.clock,
            guard=access_guard,
        ),
        record_loss=RecordLossUseCase(
            ingredients=ingredients,
            entries=entries,
            clock=common.clock,
            guard=access_guard,
        ),
        record_receipt=RecordReceiptUseCase(
            ingredients=ingredients,
            entries=entries,
            clock=common.clock,
            guard=access_guard,
        ),
        rename_ingredient=RenameIngredientUseCase(
            ingredients=ingredients,
            guard=access_guard,
        ),
        reverse_entry=ReverseEntryUseCase(
            ingredients=ingredients,
            entries=entries,
            clock=common.clock,
            guard=access_guard,
        ),
        get_recipe=GetRecipeUseCase(
            recipes=recipes,
            ingredients=ingredients,
            products=products,
            guard=access_guard,
        ),
        list_products_without_recipe=ListProductsWithoutRecipeUseCase(
            recipes=recipes,
            products=products,
            guard=access_guard,
        ),
        save_recipe=SaveRecipeUseCase(
            recipes=recipes,
            ingredients=ingredients,
            products=products,
            guard=access_guard,
        ),
        access_guard=access_guard,
        link_supplier_item=LinkSupplierItemUseCase(
            links=links,
            ingredients=ingredients,
            guard=access_guard,
        ),
        list_invoices=ListInvoicesUseCase(
            invoices=invoices,
            authors=authors,
            guard=access_guard,
        ),
        preview_invoice=PreviewInvoiceUseCase(
            reader=invoice_reader,
            invoices=invoices,
            links=links,
            ingredients=ingredients,
            guard=access_guard,
        ),
        receive_invoice=ReceiveInvoiceUseCase(
            reader=invoice_reader,
            invoices=invoices,
            links=links,
            ingredients=ingredients,
            ids=common.id_generator,
            clock=common.clock,
            guard=access_guard,
        ),
        reverse_invoice=ReverseInvoiceUseCase(
            invoices=invoices,
            clock=common.clock,
            guard=access_guard,
        ),
        set_not_stock=SetNotStockUseCase(
            links=links,
            guard=access_guard,
        ),
        deplete_sales_day=DepleteSalesDayUseCase(
            sales=sales,
            products=products,
            recipes=recipes,
            ingredients=ingredients,
            timezones=timezones,
            depletions=depletions,
            clock=common.clock,
            guard=access_guard,
        ),
        get_sales_depletion=GetSalesDepletionUseCase(
            sales=sales,
            products=products,
            recipes=recipes,
            ingredients=ingredients,
            timezones=timezones,
            depletions=depletions,
            authors=authors,
            clock=common.clock,
            guard=access_guard,
        ),
        clear_reorder_point=ClearReorderPointUseCase(
            points=points,
            ingredients=ingredients,
            guard=access_guard,
        ),
        get_stock_alert=GetStockAlertUseCase(
            alerts=alerts,
            guard=access_guard,
        ),
        list_reorder_points=ListReorderPointsUseCase(
            points=points,
            ingredients=ingredients,
            entries=entries,
            guard=access_guard,
        ),
        set_reorder_point=SetReorderPointUseCase(
            points=points,
            ingredients=ingredients,
            entries=entries,
            guard=access_guard,
        ),
        set_stock_alert=SetStockAlertUseCase(
            alerts=alerts,
            guard=access_guard,
        ),
    )


def wire_inventory_http(
    deps: InventoryDependencies,
) -> tuple[ModuleHttp, ModuleHttp, ModuleHttp]:
    """As rotas de inventory, em três blocos: o estoque, a nota, e a baixa com a reposição.

    São blocos porque a ordem das rotas é a do OpenAPI publicado, e entre eles há rotas de outros
    módulos.
    """
    stock = ModuleHttp(
        routers=(router.router,),
        dependency_overrides={
            dependencies.get_access_guard: lambda: deps.access_guard,
            router._get_create_ingredient: lambda: deps.create_ingredient,
            router._get_delete_ingredient: lambda: deps.delete_ingredient,
            router._get_list_stock: lambda: deps.list_stock,
            router._get_list_stock_entries: lambda: deps.list_stock_entries,
            router._get_record_count: lambda: deps.record_count,
            router._get_record_loss: lambda: deps.record_loss,
            router._get_record_receipt: lambda: deps.record_receipt,
            router._get_rename_ingredient: lambda: deps.rename_ingredient,
            router._get_reverse_entry: lambda: deps.reverse_entry,
            router._get_get_recipe: lambda: deps.get_recipe,
            router._get_list_products_without_recipe: lambda: deps.list_products_without_recipe,
            router._get_save_recipe: lambda: deps.save_recipe,
        },
        register_error_handlers=(error_handlers.register_inventory_error_handlers,),
    )
    invoices = ModuleHttp(
        routers=(invoices_router.router,),
        dependency_overrides={
            invoices_router._get_link_supplier_item: lambda: deps.link_supplier_item,
            invoices_router._get_list_invoices: lambda: deps.list_invoices,
            invoices_router._get_preview_invoice: lambda: deps.preview_invoice,
            invoices_router._get_receive_invoice: lambda: deps.receive_invoice,
            invoices_router._get_reverse_invoice: lambda: deps.reverse_invoice,
            invoices_router._get_set_not_stock: lambda: deps.set_not_stock,
        },
    )
    depletion_and_replenishment = ModuleHttp(
        routers=(sales_depletions_router.router, replenishment_router.router),
        dependency_overrides={
            sales_depletions_router._get_deplete_sales_day: lambda: deps.deplete_sales_day,
            sales_depletions_router._get_get_sales_depletion: lambda: deps.get_sales_depletion,
            replenishment_router._get_clear_reorder_point: lambda: deps.clear_reorder_point,
            replenishment_router._get_get_stock_alert: lambda: deps.get_stock_alert,
            replenishment_router._get_list_reorder_points: lambda: deps.list_reorder_points,
            replenishment_router._get_set_reorder_point: lambda: deps.set_reorder_point,
            replenishment_router._get_set_stock_alert: lambda: deps.set_stock_alert,
        },
    )
    return stock, invoices, depletion_and_replenishment
