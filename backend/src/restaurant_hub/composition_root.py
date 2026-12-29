"""Composition Root — único ponto de wiring de dependências da aplicação.

Este módulo é o ÚNICO lugar que conhece as implementações concretas. Ele instancia
cada dependência de infraestrutura e injeta nas camadas de aplicação. Se você
precisar trocar uma implementação (ex: Postgres → DynamoDB), mude APENAS aqui.
Nenhuma regra de negócio deve ser alterada.

Regra: nenhum outro módulo deve instanciar diretamente classes de `infrastructure/`
ou de `adapters/`. Há teste mecânico disso **por bounded context** —
`tests/unit/features/identity/adapters/test_composition_root_identity.py` e
`tests/unit/features/staff/adapters/test_composition_root_staff.py` (e, desde a Stage 4.4,
`tests/unit/features/scheduling/adapters/test_composition_root_scheduling.py`) — porque a
varredura de cada um é ancorada no seu próprio pacote de adapters: a de identity
não olha para `features/staff/adapters`, então um BC novo sem o seu teste entra
descoberto e o gate existente continua verde. A regra é fácil de violar sem
querer e invisível numa revisão de diff.

**Sobre o `ignore_imports` que este arquivo motiva** (Stage 2.3): a partir daqui o
composition root importa `features.identity.adapters`, e
`shared/infrastructure/http/app.py` importa o composition root. A cadeia
`shared → composition_root → features.adapters` viola literalmente o contrato
`shared-independence` do import-linter, e é a **exceção declarada em LAYOUT §6**.
A supressão lá é a mais estreita possível: só este par.

**Sobre os imports do adapter de entrada** (issue #45): até aqui eles passavam por
`importlib`, porque o pacote se chamava `in` — palavra reservada do Python, e
`from ...adapters.in.http...` é **SyntaxError**, não ImportError. O diretório
passou a se chamar `inbound/`, e com isso os imports voltaram a ser estáticos.
Não é cosmético: enquanto eram dinâmicos, **nenhuma** dessas arestas aparecia no
grafo do import-linter — o contorno da keyword era, ele próprio, um ponto cego.

**Por que o composition root entrega também o mapa de `dependency_overrides`:** as
chaves desse dicionário são os provedores `_get_*` definidos dentro de `router.py`.
Se `app.py` tivesse de alcançá-los, `shared` passaria a importar feature — e a
supressão estreita acima deixaria de bastar. Entregando o mapa pronto, `app.py`
continua sem conhecer feature nenhuma.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from fastapi import APIRouter, FastAPI, Request
from sqlalchemy import Engine

# --- billing (Stage 13.2) — adapters, o guard e os três use cases, num bloco próprio
from restaurant_hub.features.billing.adapters.inbound.http import (
    dependencies as billing_dependencies_module,
)
from restaurant_hub.features.billing.adapters.inbound.http import (
    error_handlers as billing_error_handlers_module,
)
from restaurant_hub.features.billing.adapters.inbound.http import (
    router as billing_router_module,
)
from restaurant_hub.features.billing.adapters.inbound.http import (
    signup_availability_router as billing_signup_availability_router_module,
)
from restaurant_hub.features.billing.adapters.inbound.http import (
    signup_router as billing_signup_router_module,
)
from restaurant_hub.features.billing.adapters.out.identity.local_access_guard import (
    LocalAccessGuard as BillingLocalAccessGuard,
)
from restaurant_hub.features.billing.adapters.out.identity.local_owner_accounts import (
    LocalOwnerAccounts,
)
from restaurant_hub.features.billing.adapters.out.identity.local_restaurant_directory import (
    LocalRestaurantDirectory,
)
from restaurant_hub.features.billing.adapters.out.postgres.signup_repository import (
    PostgresSignupRepository,
)
from restaurant_hub.features.billing.adapters.out.postgres.subscription_repository import (
    PostgresSubscriptionRepository,
)
from restaurant_hub.features.billing.adapters.out.security.signup_link_issuer import (
    Sha256SignupLinkIssuer,
)
from restaurant_hub.features.billing.application.facade import (
    BillingReadFacade,
    BillingWriteAccessFacade,
)
from restaurant_hub.features.billing.application.ports.out.access_guard import (
    AccessGuard as BillingAccessGuard,
)
from restaurant_hub.features.billing.application.use_cases.confirm_signup import (
    ConfirmSignupUseCase,
)
from restaurant_hub.features.billing.application.use_cases.get_signup_availability import (
    GetSignupAvailabilityUseCase,
)
from restaurant_hub.features.billing.application.use_cases.get_subscription import (
    GetSubscriptionUseCase,
)
from restaurant_hub.features.billing.application.use_cases.list_subscriptions import (
    ListSubscriptionsUseCase,
)
from restaurant_hub.features.billing.application.use_cases.record_payment import (
    RecordPaymentUseCase,
)
from restaurant_hub.features.billing.application.use_cases.request_signup import (
    RequestSignupUseCase,
)
from restaurant_hub.features.billing.domain.exceptions.errors import SubscriptionReadOnlyError
from restaurant_hub.features.billing.domain.value_objects.money import Money
from restaurant_hub.features.billing.domain.value_objects.plan import Plan
from restaurant_hub.features.billing.domain.value_objects.signup_limits import (
    SIGNUP_WINDOW,
    SignupLimits,
)

# --- billing (Stage 13.3) — a cobrança pelo provedor de pagamento, num bloco próprio
# isort: split
from restaurant_hub.features.billing.adapters.inbound.http import (
    payment_router as billing_payment_router_module,
)
from restaurant_hub.features.billing.adapters.inbound.http.payment_notice import (
    NoticeAuthenticator,
)
from restaurant_hub.features.billing.adapters.out.asaas.asaas_client import AsaasClient
from restaurant_hub.features.billing.adapters.out.asaas.asaas_payment_provider import (
    AsaasPaymentProvider,
)
from restaurant_hub.features.billing.adapters.out.postgres.charge_repository import (
    PostgresChargeRepository,
)
from restaurant_hub.features.billing.application.use_cases.handle_payment_notice import (
    HandlePaymentNoticeUseCase,
)
from restaurant_hub.features.billing.application.use_cases.issue_charge import (
    IssueChargeUseCase,
)

# --- catalog (Stage 9.1) — adapters, o guard e os três use cases, num bloco próprio
from restaurant_hub.features.catalog.adapters.inbound.http import (
    dependencies as catalog_dependencies_module,
)
from restaurant_hub.features.catalog.adapters.inbound.http import (
    error_handlers as catalog_error_handlers_module,
)
from restaurant_hub.features.catalog.adapters.inbound.http import (
    router as catalog_router_module,
)
from restaurant_hub.features.catalog.adapters.out.identity.local_access_guard import (
    LocalAccessGuard as CatalogLocalAccessGuard,
)
from restaurant_hub.features.catalog.adapters.out.pos.local_pos_product_reader import (
    LocalPosProductReader,
)
from restaurant_hub.features.catalog.adapters.out.postgres.menu_repository import (
    PostgresMenuRepository,
)
from restaurant_hub.features.catalog.adapters.out.postgres.product_repository import (
    PostgresProductRepository,
)
from restaurant_hub.features.catalog.application.facade import CatalogReadFacade
from restaurant_hub.features.catalog.application.ports.out.access_guard import (
    AccessGuard as CatalogAccessGuard,
)
from restaurant_hub.features.catalog.application.use_cases.create_product import (
    CreateProductUseCase,
)
from restaurant_hub.features.catalog.application.use_cases.edit_menu_item import (
    EditMenuItemUseCase,
)
from restaurant_hub.features.catalog.application.use_cases.get_unit_menu import GetUnitMenuUseCase
from restaurant_hub.features.catalog.application.use_cases.import_pos_products import (
    ImportPosProductsUseCase,
)
from restaurant_hub.features.catalog.application.use_cases.list_menu_items import (
    ListMenuItemsUseCase,
)
from restaurant_hub.features.catalog.application.use_cases.list_products import ListProductsUseCase
from restaurant_hub.features.catalog.application.use_cases.preview_pos_import import (
    PreviewPosImportUseCase,
)
from restaurant_hub.features.catalog.application.use_cases.set_sold_out import SetSoldOutUseCase
from restaurant_hub.features.catalog.application.use_cases.update_product import (
    UpdateProductUseCase,
)

# --- delivery: o link do entregador (Stage 12.4), num bloco próprio
from restaurant_hub.features.delivery.adapters.inbound.http import (
    courier_router as delivery_courier_router_module,
)

# --- delivery (Stage 12.2) — adapters, o guard e os use cases, num bloco próprio
from restaurant_hub.features.delivery.adapters.inbound.http import (
    dependencies as delivery_dependencies_module,
)
from restaurant_hub.features.delivery.adapters.inbound.http import (
    error_handlers as delivery_error_handlers_module,
)
from restaurant_hub.features.delivery.adapters.inbound.http import (
    pos_import_router as delivery_pos_import_router_module,
)
from restaurant_hub.features.delivery.adapters.inbound.http import (
    router as delivery_router_module,
)
from restaurant_hub.features.delivery.adapters.out.identity.local_access_guard import (
    LocalAccessGuard as DeliveryLocalAccessGuard,
)
from restaurant_hub.features.delivery.adapters.out.identity.local_unit_timezone_reader import (
    LocalUnitTimezoneReader,
)
from restaurant_hub.features.delivery.adapters.out.pos.local_pos_order_reader import (
    LocalPosOrderReader,
)
from restaurant_hub.features.delivery.adapters.out.postgres.courier_link_repository import (
    PostgresCourierLinkRepository,
)
from restaurant_hub.features.delivery.adapters.out.postgres.courier_repository import (
    PostgresCourierRepository,
)
from restaurant_hub.features.delivery.adapters.out.postgres.delivery_repository import (
    PostgresDeliveryRepository,
)

# --- delivery: a saída (Stage 12.3), num bloco próprio
from restaurant_hub.features.delivery.adapters.out.postgres.delivery_run_repository import (
    PostgresDeliveryRunRepository,
)
from restaurant_hub.features.delivery.adapters.out.postgres.pos_order_repository import (
    PostgresPosOrderRepository,
)
from restaurant_hub.features.delivery.adapters.out.security.courier_link_issuer import (
    Sha256CourierLinkIssuer,
)
from restaurant_hub.features.delivery.application.ports.out.access_guard import (
    AccessGuard as DeliveryAccessGuard,
)
from restaurant_hub.features.delivery.application.use_cases._courier_access import (
    CourierAccess,
    CourierLimits,
)
from restaurant_hub.features.delivery.application.use_cases.cancel_run import (
    CancelRunUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.complete_delivery import (
    CompleteDeliveryUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.create_courier import (
    CreateCourierUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.create_delivery import (
    CreateDeliveryUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.create_run import (
    CreateRunUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.depart_run import (
    DepartRunUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.dispatch_delivery import (
    DispatchDeliveryUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.erase_customer_data import (
    EraseCustomerDataUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.fail_delivery import (
    FailDeliveryUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.get_courier_link import (
    GetCourierLinkUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.get_courier_run import (
    GetCourierRunUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.get_run import (
    GetRunUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.import_pos_orders import (
    ImportPosOrdersUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.issue_courier_link import (
    IssueCourierLinkUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.list_couriers import (
    ListCouriersUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.list_deliveries import (
    ListDeliveriesUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.list_runs import (
    ListRunsUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.record_courier_outcome import (
    RecordCourierOutcomeUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.record_stop_outcome import (
    RecordStopOutcomeUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.revoke_courier_link import (
    RevokeCourierLinkUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.update_courier import (
    UpdateCourierUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.update_delivery import (
    UpdateDeliveryUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.update_run import (
    UpdateRunUseCase,
)

# --- hub (Stages 8.1 e 8.2) — os quatro gateways, o use case e a borda, num bloco próprio
from restaurant_hub.features.hub.adapters.inbound.http import (
    dependencies as hub_dependencies_module,
)
from restaurant_hub.features.hub.adapters.inbound.http import (
    error_handlers as hub_error_handlers_module,
)
from restaurant_hub.features.hub.adapters.inbound.http import (
    router as hub_router_module,
)
from restaurant_hub.features.hub.adapters.out.identity.local_access_guard import (
    LocalAccessGuard as HubLocalAccessGuard,
)
from restaurant_hub.features.hub.adapters.out.identity.local_unit_directory import (
    LocalUnitDirectory,
)
from restaurant_hub.features.hub.adapters.out.scheduling.local_schedule_read_adapter import (
    LocalScheduleReadAdapter as HubLocalScheduleReadAdapter,
)
from restaurant_hub.features.hub.adapters.out.staff.local_staff_read_adapter import (
    LocalStaffReadAdapter as HubLocalStaffReadAdapter,
)
from restaurant_hub.features.hub.adapters.out.timeclock.local_attendance_read_adapter import (
    LocalAttendanceReadAdapter,
)
from restaurant_hub.features.hub.application.ports.out.access_guard import (
    AccessGuard as HubAccessGuard,
)
from restaurant_hub.features.hub.application.use_cases.get_hub_overview import (
    GetHubOverviewUseCase,
)
from restaurant_hub.features.identity.adapters.inbound.http import (
    dependencies as dependencies_module,
)
from restaurant_hub.features.identity.adapters.inbound.http import (
    error_handlers as error_handlers_module,
)
from restaurant_hub.features.identity.adapters.inbound.http import router as router_module
from restaurant_hub.features.identity.adapters.out.postgres.module_settings_repository import (
    PostgresModuleSettingsRepository,
)
from restaurant_hub.features.identity.adapters.out.postgres.password_setup_token_repository import (
    PostgresPasswordSetupTokenRepository,
)
from restaurant_hub.features.identity.adapters.out.postgres.restaurant_repository import (
    PostgresRestaurantRepository,
)
from restaurant_hub.features.identity.adapters.out.postgres.session_repository import (
    PostgresSessionRepository,
)
from restaurant_hub.features.identity.adapters.out.postgres.unit_of_work import (
    PostgresUnitOfWork,
)
from restaurant_hub.features.identity.adapters.out.postgres.unit_repository import (
    PostgresUnitRepository,
)
from restaurant_hub.features.identity.adapters.out.postgres.user_repository import (
    PostgresUserRepository,
)
from restaurant_hub.features.identity.adapters.out.security.argon2_hasher import (
    Argon2PasswordHasher,
)
from restaurant_hub.features.identity.adapters.out.security.jwt_issuer import (
    JwtTokenIssuer,
)
from restaurant_hub.features.identity.adapters.out.security.setup_token_issuer import (
    Sha256SetupTokenIssuer,
)
from restaurant_hub.features.identity.application.facade import (
    IdentityAccessFacade,
    IdentityAccountNameFacade,
    IdentityAudienceFacade,
    IdentityFacade,
    IdentityModuleFacade,
    IdentityRestaurantFacade,
    IdentitySignupFacade,
    IdentitySystemActorFacade,
    IdentityUnitFacade,
    IdentityVisibleUnitsFacade,
)
from restaurant_hub.features.identity.application.use_cases._attempt_limit import (
    AttemptGate,
    AttemptLimits,
)
from restaurant_hub.features.identity.application.use_cases.authenticate_user import (
    AuthenticateUserUseCase,
)
from restaurant_hub.features.identity.application.use_cases.authorize_action import (
    AuthorizeActionUseCase,
)
from restaurant_hub.features.identity.application.use_cases.change_account_status import (
    ChangeAccountStatusUseCase,
)
from restaurant_hub.features.identity.application.use_cases.change_my_name import (
    ChangeMyNameUseCase,
)
from restaurant_hub.features.identity.application.use_cases.check_email_registered import (
    CheckEmailRegisteredUseCase,
)
from restaurant_hub.features.identity.application.use_cases.correct_owner_email import (
    CorrectOwnerEmailUseCase,
)
from restaurant_hub.features.identity.application.use_cases.create_unit import (
    CreateUnitUseCase,
)
from restaurant_hub.features.identity.application.use_cases.create_user import (
    CreateUserUseCase,
)
from restaurant_hub.features.identity.application.use_cases.find_account_by_email import (
    FindAccountByEmailUseCase,
)
from restaurant_hub.features.identity.application.use_cases.get_account_role import (
    GetAccountRoleUseCase,
)
from restaurant_hub.features.identity.application.use_cases.get_login_emails import (
    GetLoginEmailsUseCase,
)
from restaurant_hub.features.identity.application.use_cases.get_module_settings import (
    GetModuleSettingsUseCase,
)
from restaurant_hub.features.identity.application.use_cases.get_my_account import (
    GetMyAccountUseCase,
)
from restaurant_hub.features.identity.application.use_cases.get_unit_timezone import (
    GetUnitTimezoneUseCase,
)
from restaurant_hub.features.identity.application.use_cases.invite_owner import (
    InviteOwnerUseCase,
)
from restaurant_hub.features.identity.application.use_cases.invite_user import (
    InviteUserUseCase,
)
from restaurant_hub.features.identity.application.use_cases.issue_system_actor import (
    IssueSystemActorUseCase,
)
from restaurant_hub.features.identity.application.use_cases.list_platform_restaurants import (
    ListPlatformRestaurantsUseCase,
)
from restaurant_hub.features.identity.application.use_cases.list_users import (
    ListUsersUseCase,
)
from restaurant_hub.features.identity.application.use_cases.open_restaurant import (
    OpenRestaurantUseCase,
)
from restaurant_hub.features.identity.application.use_cases.provision_account import (
    ProvisionAccountUseCase,
)
from restaurant_hub.features.identity.application.use_cases.provision_restaurant import (
    ProvisionRestaurantUseCase,
)
from restaurant_hub.features.identity.application.use_cases.read_account_names import (
    ReadAccountNamesUseCase,
)
from restaurant_hub.features.identity.application.use_cases.read_module_settings import (
    ReadModuleSettingsUseCase,
)
from restaurant_hub.features.identity.application.use_cases.read_restaurant_directory import (
    ReadRestaurantDirectoryUseCase,
)
from restaurant_hub.features.identity.application.use_cases.read_unit_audience import (
    ReadUnitAudienceUseCase,
)
from restaurant_hub.features.identity.application.use_cases.refresh_session import (
    RefreshSessionUseCase,
)
from restaurant_hub.features.identity.application.use_cases.reissue_setup_link import (
    ReissueSetupLinkUseCase,
)
from restaurant_hub.features.identity.application.use_cases.request_password_reset import (
    RequestPasswordResetUseCase,
)
from restaurant_hub.features.identity.application.use_cases.revoke_all_sessions import (
    RevokeAllSessionsUseCase,
)
from restaurant_hub.features.identity.application.use_cases.revoke_session import (
    RevokeSessionUseCase,
)
from restaurant_hub.features.identity.application.use_cases.send_invitation import (
    SendInvitationUseCase,
)
from restaurant_hub.features.identity.application.use_cases.set_password_with_token import (
    SetPasswordWithTokenUseCase,
)
from restaurant_hub.features.identity.application.use_cases.start_impersonation import (
    StartImpersonationUseCase,
)
from restaurant_hub.features.identity.application.use_cases.update_module_settings import (
    UpdateModuleSettingsUseCase,
)
from restaurant_hub.features.identity.application.use_cases.update_unit import (
    UpdateUnitUseCase,
)
from restaurant_hub.features.identity.application.use_cases.update_user_access import (
    UpdateUserAccessUseCase,
)
from restaurant_hub.features.identity.domain.value_objects.permission import Permission

# --- inventory (Stages 9.2 e 9.4) — adapters, o guard e os use cases, num bloco próprio
from restaurant_hub.features.inventory.adapters.inbound.http import (
    dependencies as inventory_dependencies_module,
)
from restaurant_hub.features.inventory.adapters.inbound.http import (
    error_handlers as inventory_error_handlers_module,
)
from restaurant_hub.features.inventory.adapters.inbound.http import (
    invoices_router as inventory_invoices_router_module,
)

# --- inventory, ponto de reposição e aviso (Stage 9.7)
from restaurant_hub.features.inventory.adapters.inbound.http import (
    replenishment_router as inventory_replenishment_router_module,
)
from restaurant_hub.features.inventory.adapters.inbound.http import (
    router as inventory_router_module,
)
from restaurant_hub.features.inventory.adapters.inbound.http import (
    sales_depletions_router as inventory_sales_depletions_router_module,
)
from restaurant_hub.features.inventory.adapters.out.catalog.local_product_read_adapter import (
    LocalProductReadAdapter,
)
from restaurant_hub.features.inventory.adapters.out.identity.local_access_guard import (
    LocalAccessGuard as InventoryLocalAccessGuard,
)
from restaurant_hub.features.inventory.adapters.out.identity.local_alert_audience import (
    LocalAlertAudienceDirectory,
)
from restaurant_hub.features.inventory.adapters.out.identity.local_author_names import (
    LocalAuthorNames as InventoryLocalAuthorNames,
)
from restaurant_hub.features.inventory.adapters.out.identity.local_unit_timezone_reader import (
    LocalUnitTimezoneReader as InventoryUnitTimezoneReader,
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
from restaurant_hub.features.inventory.application.ports.out.access_guard import (
    AccessGuard as InventoryAccessGuard,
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
from restaurant_hub.features.inventory.application.use_cases.list_stock import (
    ListStockUseCase,
)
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
from restaurant_hub.features.inventory.application.use_cases.record_loss import (
    RecordLossUseCase,
)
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

# --- ordering, o envio ao caixa (Stage 11.5)
from restaurant_hub.features.ordering.adapters.inbound.cli.send_orders_job import (
    SendTableOrdersJob,
)

# --- ordering (Stage 11.2) — adapters, o guard e os use cases, num bloco próprio
from restaurant_hub.features.ordering.adapters.inbound.http import (
    dependencies as ordering_dependencies_module,
)
from restaurant_hub.features.ordering.adapters.inbound.http import (
    error_handlers as ordering_error_handlers_module,
)
from restaurant_hub.features.ordering.adapters.inbound.http import (
    public_router as ordering_public_router_module,
)
from restaurant_hub.features.ordering.adapters.inbound.http import (
    router as ordering_router_module,
)
from restaurant_hub.features.ordering.adapters.inbound.http import (
    till_router as ordering_till_router_module,
)
from restaurant_hub.features.ordering.adapters.out.billing.local_write_permit import (
    LocalWritePermit,
)
from restaurant_hub.features.ordering.adapters.out.catalog.local_menu import LocalMenu
from restaurant_hub.features.ordering.adapters.out.catalog.local_product_codes import (
    LocalProductCodes,
)
from restaurant_hub.features.ordering.adapters.out.identity.local_access_guard import (
    LocalAccessGuard as OrderingLocalAccessGuard,
)
from restaurant_hub.features.ordering.adapters.out.identity.local_author_names import (
    LocalAuthorNames as OrderingLocalAuthorNames,
)
from restaurant_hub.features.ordering.adapters.out.identity.local_module_switch import (
    LocalModuleSwitch,
)
from restaurant_hub.features.ordering.adapters.out.pos.local_till import LocalTill
from restaurant_hub.features.ordering.adapters.out.postgres.dining_table_repository import (
    PostgresDiningTableRepository,
)
from restaurant_hub.features.ordering.adapters.out.postgres.order_repository import (
    PostgresOrderRepository,
)
from restaurant_hub.features.ordering.adapters.out.postgres.table_service_repository import (
    PostgresTableServiceRepository,
)
from restaurant_hub.features.ordering.adapters.out.postgres.till_submission_repository import (
    PostgresTillSubmissionRepository,
)
from restaurant_hub.features.ordering.adapters.out.security.random_table_code_generator import (
    RandomTableCodeGenerator,
)
from restaurant_hub.features.ordering.application.ports.out.access_guard import (
    AccessGuard as OrderingAccessGuard,
)
from restaurant_hub.features.ordering.application.use_cases._table_access import (
    PublicLimits,
    TableAccess,
)
from restaurant_hub.features.ordering.application.use_cases.change_order_status import (
    ChangeOrderStatusUseCase,
)
from restaurant_hub.features.ordering.application.use_cases.close_table_service import (
    CloseTableServiceUseCase,
)
from restaurant_hub.features.ordering.application.use_cases.create_table import (
    CreateTableUseCase,
)
from restaurant_hub.features.ordering.application.use_cases.get_customer_menu import (
    GetCustomerMenuUseCase,
)
from restaurant_hub.features.ordering.application.use_cases.get_customer_orders import (
    GetCustomerOrdersUseCase,
)
from restaurant_hub.features.ordering.application.use_cases.get_table_service import (
    GetTableServiceUseCase,
)
from restaurant_hub.features.ordering.application.use_cases.get_till_sending import (
    GetTillSendingUseCase,
)
from restaurant_hub.features.ordering.application.use_cases.hold_till_order import (
    HoldTillOrderUseCase,
)
from restaurant_hub.features.ordering.application.use_cases.list_due_till_units import (
    ListDueTillUnitsUseCase,
)
from restaurant_hub.features.ordering.application.use_cases.list_kitchen_queue import (
    ListKitchenQueueUseCase,
)
from restaurant_hub.features.ordering.application.use_cases.list_tables import (
    ListTablesUseCase,
)
from restaurant_hub.features.ordering.application.use_cases.list_till_orders import (
    ListTillOrdersUseCase,
)
from restaurant_hub.features.ordering.application.use_cases.open_table_service import (
    OpenTableServiceUseCase,
)
from restaurant_hub.features.ordering.application.use_cases.place_customer_order import (
    PlaceCustomerOrderUseCase,
)
from restaurant_hub.features.ordering.application.use_cases.place_order import (
    PlaceOrderUseCase,
)
from restaurant_hub.features.ordering.application.use_cases.resend_till_order import (
    ResendTillOrderUseCase,
)
from restaurant_hub.features.ordering.application.use_cases.rotate_table_code import (
    RotateTableCodeUseCase,
)
from restaurant_hub.features.ordering.application.use_cases.send_due_orders import (
    SendDueOrdersUseCase,
)
from restaurant_hub.features.ordering.application.use_cases.settle_till_order import (
    SettleTillOrderUseCase,
)
from restaurant_hub.features.ordering.application.use_cases.update_table import (
    UpdateTableUseCase,
)

# --- pos (Stages 10.1 e 10.3) — adapters, o guard e os use cases, num bloco próprio
from restaurant_hub.features.pos.adapters.inbound.cli.sales_sync_job import SalesSyncJob
from restaurant_hub.features.pos.adapters.inbound.http import (
    dependencies as pos_dependencies_module,
)
from restaurant_hub.features.pos.adapters.inbound.http import (
    error_handlers as pos_error_handlers_module,
)
from restaurant_hub.features.pos.adapters.inbound.http import (
    router as pos_router_module,
)
from restaurant_hub.features.pos.adapters.out.eyemobile.eyemobile_client import EyemobileClient
from restaurant_hub.features.pos.adapters.out.eyemobile.eyemobile_delivery_orders import (
    EyemobileDeliveryOrders,
)
from restaurant_hub.features.pos.adapters.out.eyemobile.eyemobile_order_intake import (
    EyemobileOrderIntake,
)
from restaurant_hub.features.pos.adapters.out.eyemobile.eyemobile_sales_feed import (
    EyemobileSalesFeed,
)
from restaurant_hub.features.pos.adapters.out.fernet.credential_cipher import CredentialCipher
from restaurant_hub.features.pos.adapters.out.identity.local_access_guard import (
    LocalAccessGuard as PosLocalAccessGuard,
)
from restaurant_hub.features.pos.adapters.out.identity.local_author_names import (
    LocalAuthorNames as PosLocalAuthorNames,
)
from restaurant_hub.features.pos.adapters.out.identity.local_unit_timezone_reader import (
    LocalUnitTimezoneReader as PosLocalUnitTimezoneReader,
)
from restaurant_hub.features.pos.adapters.out.postgres.pos_credential_repository import (
    PostgresPosCredentialRepository,
)
from restaurant_hub.features.pos.adapters.out.postgres.sales_day_repository import (
    PostgresSalesDayRepository,
)
from restaurant_hub.features.pos.adapters.out.postgres.shop_link_repository import (
    PostgresShopLinkRepository,
)
from restaurant_hub.features.pos.application.facade import (
    PosDeliveryOrderFacade,
    PosOrderFacade,
    PosProductFacade,
    SalesReadFacade,
)
from restaurant_hub.features.pos.application.ports.out.access_guard import (
    AccessGuard as PosAccessGuard,
)
from restaurant_hub.features.pos.application.use_cases.delete_pos_credentials import (
    DeletePosCredentialsUseCase,
)
from restaurant_hub.features.pos.application.use_cases.import_sales_file import (
    ImportSalesFileUseCase,
)
from restaurant_hub.features.pos.application.use_cases.link_unit_shop import (
    LinkUnitShopUseCase,
)
from restaurant_hub.features.pos.application.use_cases.list_linked_units import (
    ListLinkedUnitsUseCase,
)
from restaurant_hub.features.pos.application.use_cases.list_pos_shops import (
    ListPosShopsUseCase,
)
from restaurant_hub.features.pos.application.use_cases.read_pos_connection import (
    ReadPosConnectionUseCase,
)
from restaurant_hub.features.pos.application.use_cases.read_sales_day import ReadSalesDayUseCase
from restaurant_hub.features.pos.application.use_cases.read_sales_month import (
    ReadSalesMonthUseCase,
)
from restaurant_hub.features.pos.application.use_cases.save_pos_credentials import (
    SavePosCredentialsUseCase,
)
from restaurant_hub.features.pos.application.use_cases.sync_recent_sales import (
    SyncRecentSalesUseCase,
)
from restaurant_hub.features.pos.application.use_cases.sync_sales import (
    SyncSalesUseCase,
)
from restaurant_hub.features.pos.application.use_cases.unlink_unit_shop import (
    UnlinkUnitShopUseCase,
)

# --- scheduling (Stages 4.4 e 4.5) — adapters, o guard e os sete use cases, num bloco próprio
from restaurant_hub.features.scheduling.adapters.inbound.http import (
    dependencies as scheduling_dependencies_module,
)
from restaurant_hub.features.scheduling.adapters.inbound.http import (
    error_handlers as scheduling_error_handlers_module,
)
from restaurant_hub.features.scheduling.adapters.inbound.http import (
    router as scheduling_router_module,
)
from restaurant_hub.features.scheduling.adapters.out.identity.local_access_guard import (
    LocalAccessGuard as SchedulingLocalAccessGuard,
)
from restaurant_hub.features.scheduling.adapters.out.identity.local_login_email_directory import (
    LocalLoginEmailDirectory,
)
from restaurant_hub.features.scheduling.adapters.out.postgres.schedule_config_repository import (
    PostgresScheduleConfigRepository,
)
from restaurant_hub.features.scheduling.adapters.out.postgres.schedule_repository import (
    PostgresScheduleRepository,
)
from restaurant_hub.features.scheduling.adapters.out.staff.local_staff_read_adapter import (
    LocalStaffReadAdapter,
)
from restaurant_hub.features.scheduling.application.facade import ScheduleReadFacade
from restaurant_hub.features.scheduling.application.ports.out.access_guard import (
    AccessGuard as SchedulingAccessGuard,
)
from restaurant_hub.features.scheduling.application.use_cases.create_schedule import (
    CreateScheduleUseCase,
)
from restaurant_hub.features.scheduling.application.use_cases.evaluate_schedule import (
    EvaluateScheduleUseCase,
)
from restaurant_hub.features.scheduling.application.use_cases.get_calendar import (
    GetCalendarUseCase,
)
from restaurant_hub.features.scheduling.application.use_cases.get_my_schedule import (
    GetMyScheduleUseCase,
)
from restaurant_hub.features.scheduling.application.use_cases.get_schedule import (
    GetScheduleUseCase,
)
from restaurant_hub.features.scheduling.application.use_cases.get_scheduling_settings import (
    GetSchedulingSettingsUseCase,
)
from restaurant_hub.features.scheduling.application.use_cases.list_past_schedules import (
    ListPastSchedulesUseCase,
)
from restaurant_hub.features.scheduling.application.use_cases.preview_autofill import (
    PreviewAutofillUseCase,
)
from restaurant_hub.features.scheduling.application.use_cases.publish_schedule import (
    PublishScheduleUseCase,
)
from restaurant_hub.features.scheduling.application.use_cases.update_scheduling_settings import (
    UpdateSchedulingSettingsUseCase,
)
from restaurant_hub.features.scheduling.domain.services.autofill.greedy_fairness_strategy import (
    GreedyFairnessStrategy,
)
from restaurant_hub.features.staff.adapters.inbound.http import (
    dependencies as staff_dependencies_module,
)
from restaurant_hub.features.staff.adapters.inbound.http import (
    error_handlers as staff_error_handlers_module,
)
from restaurant_hub.features.staff.adapters.inbound.http import (
    router as staff_router_module,
)
from restaurant_hub.features.staff.adapters.out.identity.local_access_guard import (
    LocalAccessGuard,
)
from restaurant_hub.features.staff.adapters.out.identity.local_identity_gateway import (
    LocalIdentityGateway,
)
from restaurant_hub.features.staff.adapters.out.postgres.employee_repository import (
    PostgresEmployeeRepository,
)
from restaurant_hub.features.staff.adapters.out.postgres.job_function_repository import (
    PostgresJobFunctionRepository,
)
from restaurant_hub.features.staff.application.facade import StaffReadFacade
from restaurant_hub.features.staff.application.ports.out.access_guard import AccessGuard
from restaurant_hub.features.staff.application.ports.out.identity_gateway import (
    IdentityGateway,
)
from restaurant_hub.features.staff.application.use_cases.assign_job_functions import (
    AssignJobFunctionsUseCase,
)
from restaurant_hub.features.staff.application.use_cases.change_workload_profile import (
    ChangeWorkloadProfileUseCase,
)
from restaurant_hub.features.staff.application.use_cases.copy_employee_to_unit import (
    CopyEmployeeToUnitUseCase,
)
from restaurant_hub.features.staff.application.use_cases.create_employee import (
    CreateEmployeeUseCase,
)
from restaurant_hub.features.staff.application.use_cases.create_job_function import (
    CreateJobFunctionUseCase,
)
from restaurant_hub.features.staff.application.use_cases.create_login_for_employee import (
    CreateLoginForEmployeeUseCase,
)
from restaurant_hub.features.staff.application.use_cases.deactivate_employee import (
    DeactivateEmployeeUseCase,
)
from restaurant_hub.features.staff.application.use_cases.declare_shift_preference import (
    DeclareShiftPreferenceUseCase,
)
from restaurant_hub.features.staff.application.use_cases.delete_employee import (
    DeleteEmployeeUseCase,
)
from restaurant_hub.features.staff.application.use_cases.delete_job_function import (
    DeleteJobFunctionUseCase,
)
from restaurant_hub.features.staff.application.use_cases.link_existing_login import (
    LinkExistingLoginUseCase,
)
from restaurant_hub.features.staff.application.use_cases.list_employees import (
    ListEmployeesUseCase,
)
from restaurant_hub.features.staff.application.use_cases.list_job_functions import (
    ListJobFunctionsUseCase,
)
from restaurant_hub.features.staff.application.use_cases.reactivate_employee import (
    ReactivateEmployeeUseCase,
)
from restaurant_hub.features.staff.application.use_cases.register_unavailability import (
    RegisterUnavailabilityUseCase,
)
from restaurant_hub.features.staff.application.use_cases.relink_login import (
    RelinkLoginUseCase,
)
from restaurant_hub.features.staff.application.use_cases.remove_unavailability import (
    RemoveUnavailabilityUseCase,
)
from restaurant_hub.features.staff.application.use_cases.rename_employee import (
    RenameEmployeeUseCase,
)
from restaurant_hub.features.staff.application.use_cases.rename_job_function import (
    RenameJobFunctionUseCase,
)
from restaurant_hub.features.staff.application.use_cases.set_job_function_units import (
    SetJobFunctionUnitsUseCase,
)
from restaurant_hub.features.staff.application.use_cases.unlink_login import (
    UnlinkLoginUseCase,
)

# --- timeclock (Stage 7.4) — adapters, o guard e os use cases, num bloco próprio; a borda HTTP
# é da Stage 7.5
from restaurant_hub.features.timeclock.adapters.inbound.cli.time_record_sync_job import (
    ClockAddress,
    TimeRecordSyncJob,
)
from restaurant_hub.features.timeclock.adapters.inbound.http import (
    dependencies as timeclock_dependencies_module,
)
from restaurant_hub.features.timeclock.adapters.inbound.http import (
    error_handlers as timeclock_error_handlers_module,
)
from restaurant_hub.features.timeclock.adapters.inbound.http import (
    router as timeclock_router_module,
)
from restaurant_hub.features.timeclock.adapters.out.controlid.configured_sources import (
    ConfiguredSources,
)
from restaurant_hub.features.timeclock.adapters.out.controlid.rhid_client import RhidClient
from restaurant_hub.features.timeclock.adapters.out.controlid.rhid_time_record_source import (
    RhidTimeRecordSource,
)
from restaurant_hub.features.timeclock.adapters.out.identity.local_access_guard import (
    LocalAccessGuard as TimeclockLocalAccessGuard,
)
from restaurant_hub.features.timeclock.adapters.out.identity.local_unit_timezone import (
    LocalUnitTimezone,
)
from restaurant_hub.features.timeclock.adapters.out.postgres.clock_person_link_repository import (
    PostgresClockPersonLinkRepository,
)
from restaurant_hub.features.timeclock.adapters.out.postgres.time_record_repository import (
    PostgresTimeRecordRepository,
)
from restaurant_hub.features.timeclock.adapters.out.postgres.tolerance_config_repository import (
    PostgresToleranceConfigRepository,
)
from restaurant_hub.features.timeclock.adapters.out.scheduling.local_schedule_read_adapter import (
    LocalScheduleReadAdapter,
)
from restaurant_hub.features.timeclock.adapters.out.staff.local_staff_read_adapter import (
    LocalStaffReadAdapter as TimeclockLocalStaffReadAdapter,
)
from restaurant_hub.features.timeclock.application.facade import AttendanceReadFacade
from restaurant_hub.features.timeclock.application.ports.out.access_guard import (
    AccessGuard as TimeclockAccessGuard,
)
from restaurant_hub.features.timeclock.application.use_cases.get_attendance import (
    GetAttendanceUseCase,
)
from restaurant_hub.features.timeclock.application.use_cases.get_tolerances import (
    GetTolerancesUseCase,
)
from restaurant_hub.features.timeclock.application.use_cases.link_clock_person import (
    LinkClockPersonUseCase,
)
from restaurant_hub.features.timeclock.application.use_cases.list_clock_people import (
    ListClockPeopleUseCase,
)
from restaurant_hub.features.timeclock.application.use_cases.sync_time_records import (
    SyncTimeRecordsUseCase,
)
from restaurant_hub.features.timeclock.application.use_cases.unlink_clock_person import (
    UnlinkClockPersonUseCase,
)
from restaurant_hub.features.timeclock.application.use_cases.update_tolerances import (
    UpdateTolerancesUseCase,
)
from restaurant_hub.shared.application.ports.out.email_sender import EmailSender
from restaurant_hub.shared.infrastructure.clock.system_clock import SystemClock
from restaurant_hub.shared.infrastructure.config.settings import Settings, get_settings
from restaurant_hub.shared.infrastructure.database.connection import build_engine
from restaurant_hub.shared.infrastructure.database.health_check import DatabaseHealthCheck
from restaurant_hub.shared.infrastructure.email.console_sender import ConsoleSender
from restaurant_hub.shared.infrastructure.email.refusing_sender import RefusingSender
from restaurant_hub.shared.infrastructure.http.write_gate import WriteGate
from restaurant_hub.shared.infrastructure.limits.in_memory_request_limiter import (
    InMemoryRequestLimiter,
)
from restaurant_hub.shared.infrastructure.uuid_generator.uuid4_generator import (
    Uuid4Generator,
)

# O RHiD é lido dentro de uma requisição (ADR 7.5.0001): fora do ar, a resposta sai em até 41 s.
# A página menor que o teto do RHiD é o que cabe nesse tempo; quem chama repete com `has_more`.
_RHID_TIMEOUT_SECONDS = 20.0
_RHID_ATTEMPTS = 2
_RHID_PAGE_LIMIT = 10_000


@dataclass
class ApplicationDependencies:
    """Contêiner com as dependências montadas e prontas para uso.

    Expõe **use cases**, não repositórios: a partir da Stage 2.4 os repositórios
    recuam para dentro deles, que é o que o docstring da versão anterior deste
    arquivo já antecipava. Os tipos são as classes de use case, e não ports,
    porque use case é código nosso — o que precisa ser abstrato é o que ele
    **consome**, e isso já está garantido pelas anotações de port nos construtores.
    """

    identity_authenticate_user: AuthenticateUserUseCase
    identity_refresh_session: RefreshSessionUseCase
    identity_revoke_session: RevokeSessionUseCase
    identity_provision_restaurant: ProvisionRestaurantUseCase
    identity_create_unit: CreateUnitUseCase
    identity_update_unit: UpdateUnitUseCase
    identity_get_my_account: GetMyAccountUseCase
    identity_change_my_name: ChangeMyNameUseCase
    identity_start_impersonation: StartImpersonationUseCase
    identity_list_platform_restaurants: ListPlatformRestaurantsUseCase
    identity_create_user: CreateUserUseCase
    identity_list_users: ListUsersUseCase
    identity_update_user_access: UpdateUserAccessUseCase
    identity_change_account_status: ChangeAccountStatusUseCase
    identity_invite_user: InviteUserUseCase
    identity_invite_owner: InviteOwnerUseCase
    identity_correct_owner_email: CorrectOwnerEmailUseCase
    identity_reissue_setup_link: ReissueSetupLinkUseCase
    identity_request_password_reset: RequestPasswordResetUseCase
    identity_set_password_with_token: SetPasswordWithTokenUseCase
    identity_authorize_action: AuthorizeActionUseCase
    # Tipado desde a #47. Era `Any` desde a época em que o pacote de entrada se
    # chamava `in` (inalcançável por import estático); a #45 o tornou importável
    # e a #47, que moveu o consumidor, o anotou.
    identity_guard: dependencies_module.IdentityGuard
    # Stage 13.6 — os módulos ligados do restaurante (ADR 13.6.0001).
    identity_get_module_settings: GetModuleSettingsUseCase
    identity_update_module_settings: UpdateModuleSettingsUseCase

    # --- staff (Stage 3.3) ---------------------------------------------------
    #
    # Os 16 use cases do BC, e não os dois repositórios: o docstring acima é
    # explícito ("expõe **use cases**, não repositórios"), e o bloco 3.3 do
    # roadmap lista este arquivo em `arquivos_a_modificar` (D9). Não há adapter
    # de entrada de staff ainda — ele é da 3.4 —, então estes campos nascem
    # **sem consumidor**, e o custo está declarado: CA18 prova que estão montados
    # sobre os adapters Postgres, não que estão exercitados. A alternativa
    # (esperar a 3.4) deixaria a Stage entregando persistência que nada no boot
    # da aplicação alcança.
    staff_create_job_function: CreateJobFunctionUseCase
    staff_rename_job_function: RenameJobFunctionUseCase
    staff_delete_job_function: DeleteJobFunctionUseCase
    staff_list_job_functions: ListJobFunctionsUseCase
    # Stage 3.11 — o 18º use case de staff: substituir as unidades de uma função.
    staff_set_job_function_units: SetJobFunctionUnitsUseCase
    staff_create_employee: CreateEmployeeUseCase
    staff_rename_employee: RenameEmployeeUseCase
    staff_list_employees: ListEmployeesUseCase
    staff_delete_employee: DeleteEmployeeUseCase
    staff_assign_job_functions: AssignJobFunctionsUseCase
    staff_change_workload_profile: ChangeWorkloadProfileUseCase
    staff_declare_shift_preference: DeclareShiftPreferenceUseCase
    staff_register_unavailability: RegisterUnavailabilityUseCase
    staff_remove_unavailability: RemoveUnavailabilityUseCase
    staff_deactivate_employee: DeactivateEmployeeUseCase
    staff_reactivate_employee: ReactivateEmployeeUseCase
    staff_copy_employee_to_unit: CopyEmployeeToUnitUseCase
    # Stage 3.5 — o 17º use case de staff (R17). Consome `staff_identity_gateway`,
    # como `staff_deactivate_employee` passou a consumir (R13).
    staff_create_login_for_employee: CreateLoginForEmployeeUseCase
    # Stage 3.10 — transição do vínculo de login (ADR 3.10.0001). Consome
    # `staff_identity_gateway`, como R13 e R17.
    staff_relink_login: RelinkLoginUseCase
    # Stage 3.10 — transição do vínculo de login (ADR 3.10.0001). Consome
    # `staff_identity_gateway`, como R13 e R17.
    staff_unlink_login: UnlinkLoginUseCase
    # Stage 3.10 — transição do vínculo de login (ADR 3.10.0001). Consome
    # `staff_identity_gateway`, como R13 e R17.
    staff_link_existing_login: LinkExistingLoginUseCase

    # --- staff (Stage 3.4) ---------------------------------------------------
    #
    # **O único campo anotado com um port**, e a assimetria em relação a tudo o
    # que está acima é deliberada — o docstring do contêiner explica a regra: os
    # campos de use case levam a classe concreta porque use case é código nosso,
    # e o que precisa ser abstrato é o que ele **consome**. Aqui o campo **é** o
    # consumido: quem o recebe (o router da Stage 3.6) não pode ter de mudar
    # quando a implementação mudar — e ela mudou: era `_IdentityAccessGuard`,
    # privada deste módulo, e é `LocalAccessGuard`, de
    # `staff/adapters/out/identity/`, desde a issue #47 (ADR 0.0.0016).
    #
    # Nasce **sem consumidor**, como os 16 acima e pela mesma razão declarada:
    # nenhuma rota de staff existe até a Stage 3.6 (CA21).
    staff_access_guard: AccessGuard

    # --- staff (Stage 3.5) ---------------------------------------------------
    #
    # O segundo campo anotado com um port, pela mesma regra do primeiro: é o
    # **consumido**. A implementação é `LocalIdentityGateway` sobre a
    # `IdentityFacade` — a única aresta entre os dois BCs (ADR 3.5.0001), montada
    # aqui sobre os **mesmos** repositórios, `sender` e `clock` das rotas de
    # identity, não um segundo grafo. Consumido por `staff_create_login_for_employee`
    # (R17) e `staff_deactivate_employee` (R13) — a **mesma** instância nos dois.
    staff_identity_gateway: IdentityGateway

    # --- scheduling (Stage 4.5) ----------------------------------------------
    #
    # Os sete use cases do BC, sobre os adapters Postgres e o `StaffReadPort` da 4.4 e o
    # `AccessGuard` de scheduling. Até a 4.5 o contêiner expunha, provisoriamente, os três
    # ports de dados (concept 4.4 §7 D-WIRING); eles saíram — o "expõe use cases, não
    # repositórios" do docstring voltou a valer sem exceção.
    scheduling_create_schedule: CreateScheduleUseCase
    scheduling_get_schedule: GetScheduleUseCase
    scheduling_evaluate_schedule: EvaluateScheduleUseCase
    scheduling_publish_schedule: PublishScheduleUseCase
    scheduling_get_calendar: GetCalendarUseCase
    scheduling_list_past_schedules: ListPastSchedulesUseCase
    scheduling_get_my_schedule: GetMyScheduleUseCase
    # Stage 4.8: a configuração de escala do restaurante (ADR 4.8.0001).
    scheduling_get_scheduling_settings: GetSchedulingSettingsUseCase
    scheduling_update_scheduling_settings: UpdateSchedulingSettingsUseCase
    # Stage 5.2: a prévia do auto-preenchimento.
    scheduling_preview_autofill: PreviewAutofillUseCase
    # Anotado com o **port**, como `staff_access_guard`: é o consumido pela borda.
    scheduling_access_guard: SchedulingAccessGuard

    # --- catalog (Stage 9.1) -------------------------------------------------
    catalog_create_product: CreateProductUseCase
    catalog_list_products: ListProductsUseCase
    catalog_update_product: UpdateProductUseCase
    # Stage 11.3: o cardápio.
    catalog_edit_menu_item: EditMenuItemUseCase
    catalog_get_unit_menu: GetUnitMenuUseCase
    catalog_list_menu_items: ListMenuItemsUseCase
    catalog_set_sold_out: SetSoldOutUseCase
    # Stage 10.5: a importação dos produtos do PDV.
    catalog_import_pos_products: ImportPosProductsUseCase
    catalog_preview_pos_import: PreviewPosImportUseCase
    # Anotado com o **port**, como os guards de staff e de scheduling.
    catalog_access_guard: CatalogAccessGuard

    # --- inventory (Stage 9.2) -----------------------------------------------
    inventory_create_ingredient: CreateIngredientUseCase
    inventory_delete_ingredient: DeleteIngredientUseCase
    inventory_list_stock: ListStockUseCase
    inventory_list_stock_entries: ListStockEntriesUseCase
    inventory_record_count: RecordCountUseCase
    inventory_record_loss: RecordLossUseCase
    inventory_record_receipt: RecordReceiptUseCase
    inventory_rename_ingredient: RenameIngredientUseCase
    inventory_reverse_entry: ReverseEntryUseCase
    # Stage 9.5: a ficha técnica.
    inventory_get_recipe: GetRecipeUseCase
    inventory_list_products_without_recipe: ListProductsWithoutRecipeUseCase
    inventory_save_recipe: SaveRecipeUseCase
    # Anotado com o port, como o guard dos outros BCs: é o consumido pela borda.
    inventory_access_guard: InventoryAccessGuard

    # --- pos (Stage 10.1) ----------------------------------------------------
    pos_import_sales_file: ImportSalesFileUseCase
    pos_read_sales_day: ReadSalesDayUseCase
    pos_read_sales_month: ReadSalesMonthUseCase
    pos_delete_pos_credentials: DeletePosCredentialsUseCase
    pos_link_unit_shop: LinkUnitShopUseCase
    pos_list_pos_shops: ListPosShopsUseCase
    pos_read_pos_connection: ReadPosConnectionUseCase
    pos_save_pos_credentials: SavePosCredentialsUseCase
    pos_sync_sales: SyncSalesUseCase
    pos_unlink_unit_shop: UnlinkUnitShopUseCase
    # Stage 10.4: sem rota; quem os usa é o comando agendado (`CommandDependencies`).
    pos_list_linked_units: ListLinkedUnitsUseCase
    pos_sync_recent_sales: SyncRecentSalesUseCase
    # Anotado com o port, como o guard dos outros BCs: é o consumido pela borda.
    pos_access_guard: PosAccessGuard

    # --- ordering (Stage 11.2) -----------------------------------------------
    ordering_change_order_status: ChangeOrderStatusUseCase
    ordering_close_table_service: CloseTableServiceUseCase
    ordering_create_table: CreateTableUseCase
    ordering_get_table_service: GetTableServiceUseCase
    ordering_list_kitchen_queue: ListKitchenQueueUseCase
    ordering_list_tables: ListTablesUseCase
    ordering_open_table_service: OpenTableServiceUseCase
    ordering_place_order: PlaceOrderUseCase
    ordering_rotate_table_code: RotateTableCodeUseCase
    ordering_update_table: UpdateTableUseCase
    # Anotado com o port, como o guard dos outros BCs: é o consumido pela borda.
    ordering_access_guard: OrderingAccessGuard
    # Stage 11.4 — sem login: pelo código da mesa, e não pelo guard.
    ordering_get_customer_menu: GetCustomerMenuUseCase
    ordering_get_customer_orders: GetCustomerOrdersUseCase
    ordering_place_customer_order: PlaceCustomerOrderUseCase
    # Stage 11.5 — o envio ao caixa: quatro rotas, e dois que só o comando agendado usa.
    # Issue #453 — e a rota que diz se a unidade envia.
    ordering_get_till_sending: GetTillSendingUseCase
    ordering_hold_till_order: HoldTillOrderUseCase
    ordering_list_till_orders: ListTillOrdersUseCase
    ordering_resend_till_order: ResendTillOrderUseCase
    ordering_settle_till_order: SettleTillOrderUseCase
    ordering_list_due_till_units: ListDueTillUnitsUseCase
    ordering_send_due_orders: SendDueOrdersUseCase

    # --- billing (Stage 13.2) ------------------------------------------------
    billing_get_subscription: GetSubscriptionUseCase
    billing_list_subscriptions: ListSubscriptionsUseCase
    billing_record_payment: RecordPaymentUseCase
    # Anotado com o port, como o guard dos outros BCs.
    billing_access_guard: BillingAccessGuard
    # Stage 13.5 — cadastro público. Montado sempre; as rotas, só com `signup_enabled`.
    billing_request_signup: RequestSignupUseCase
    billing_confirm_signup: ConfirmSignupUseCase
    signup_enabled: bool
    # Issue #425 — montado sempre: diz se as duas de cima estão no ar.
    billing_get_signup_availability: GetSignupAvailabilityUseCase
    # Stage 13.4: o ponto único que fecha a escrita do restaurante suspenso; `None` com o
    # bloqueio desligado na configuração (ADR 13.4.0001).
    billing_write_gate: WriteGate | None

    # --- timeclock (Stage 7.4) -----------------------------------------------
    timeclock_get_attendance: GetAttendanceUseCase
    timeclock_get_tolerances: GetTolerancesUseCase
    timeclock_link_clock_person: LinkClockPersonUseCase
    timeclock_list_clock_people: ListClockPeopleUseCase
    timeclock_sync_time_records: SyncTimeRecordsUseCase
    timeclock_unlink_clock_person: UnlinkClockPersonUseCase
    timeclock_update_tolerances: UpdateTolerancesUseCase
    # Anotado com o port, como o guard dos outros BCs: é o que a borda da 7.5 vai consumir.
    timeclock_access_guard: TimeclockAccessGuard

    # --- delivery (Stage 12.2) ------------------------------------------------
    delivery_create_courier: CreateCourierUseCase
    delivery_update_courier: UpdateCourierUseCase
    delivery_list_couriers: ListCouriersUseCase
    delivery_create_delivery: CreateDeliveryUseCase
    delivery_update_delivery: UpdateDeliveryUseCase
    delivery_dispatch_delivery: DispatchDeliveryUseCase
    delivery_complete_delivery: CompleteDeliveryUseCase
    delivery_fail_delivery: FailDeliveryUseCase
    delivery_list_deliveries: ListDeliveriesUseCase
    # Sem rota: roda pelo comando `scripts/erase_delivery_customer_data.py` (ADR 12.1.0002).
    delivery_erase_customer_data: EraseCustomerDataUseCase
    # Stage 12.3 — a saída.
    delivery_cancel_run: CancelRunUseCase
    delivery_create_run: CreateRunUseCase
    delivery_depart_run: DepartRunUseCase
    delivery_get_run: GetRunUseCase
    delivery_list_runs: ListRunsUseCase
    delivery_record_stop_outcome: RecordStopOutcomeUseCase
    delivery_update_run: UpdateRunUseCase
    # Stage 12.4 — o link do entregador: três da equipe e dois sem login.
    delivery_get_courier_link: GetCourierLinkUseCase
    delivery_issue_courier_link: IssueCourierLinkUseCase
    delivery_revoke_courier_link: RevokeCourierLinkUseCase
    delivery_get_courier_run: GetCourierRunUseCase
    delivery_record_courier_outcome: RecordCourierOutcomeUseCase
    # Stage 12.5: os pedidos trazidos do PDV.
    delivery_import_pos_orders: ImportPosOrdersUseCase
    # Anotado com o port, como o guard dos outros BCs.
    delivery_access_guard: DeliveryAccessGuard

    # --- hub (Stages 8.1 e 8.2) -----------------------------------------------
    hub_get_hub_overview: GetHubOverviewUseCase
    # Anotado com o port, como o guard dos outros BCs.
    hub_access_guard: HubAccessGuard

    # --- inventory, nota de compra (Stage 9.4) --------------------------------
    inventory_link_supplier_item: LinkSupplierItemUseCase
    inventory_list_invoices: ListInvoicesUseCase
    inventory_preview_invoice: PreviewInvoiceUseCase
    inventory_receive_invoice: ReceiveInvoiceUseCase
    inventory_reverse_invoice: ReverseInvoiceUseCase
    # Issue #445 — o item da nota que não é estoque.
    inventory_set_not_stock: SetNotStockUseCase
    # Stage 13.3 — a cobrança pelo provedor. As duas de baixo são `None` sem credencial, e a
    # rota do aviso então não existe.
    billing_issue_charge: IssueChargeUseCase
    billing_handle_payment_notice: HandlePaymentNoticeUseCase | None
    billing_notice_authenticator: NoticeAuthenticator | None

    # --- inventory, baixa pela venda do dia (Stage 9.6) -----------------------
    inventory_deplete_sales_day: DepleteSalesDayUseCase
    inventory_get_sales_depletion: GetSalesDepletionUseCase

    # --- inventory, ponto de reposição e aviso (Stage 9.7) ---------------------
    inventory_clear_reorder_point: ClearReorderPointUseCase
    inventory_get_stock_alert: GetStockAlertUseCase
    inventory_list_reorder_points: ListReorderPointsUseCase
    inventory_set_reorder_point: SetReorderPointUseCase
    inventory_set_stock_alert: SetStockAlertUseCase

    # --- operação (issue #329) -----------------------------------------------
    # A sonda do `GET /health`, com `Engine` próprio (ADR 0.0.0033).
    database_health_check: DatabaseHealthCheck


@dataclass
class CommandDependencies:
    """O que os comandos sem usuário rodam (`restaurant_hub/cli.py`, ADR 10.4.0001).

    Separado de `ApplicationDependencies`, que a borda HTTP recebe: aqui há ator de sistema
    (ADR 0.0.0037 §6).
    """

    sales_sync: SalesSyncJob
    time_record_sync: TimeRecordSyncJob
    table_order_sending: SendTableOrdersJob


@dataclass
class HttpWiring:
    """O que `create_app()` registra, montado sem que ele conheça features.

    São três peças, e as três são necessárias: os routers; os registradores de
    handlers de erro (que recebem o `app`, porque só o app registra exception
    handlers); e o mapa de overrides, cujas chaves vivem dentro dos módulos de
    router.

    **Duas viraram coleção na Stage 3.6, e uma continua mapa único — a assimetria
    é do domínio, não descuido.** Um bounded context traz o seu router e o seu
    registrador de handlers, então esses dois são por-BC e se acumulam. Já as
    chaves de `dependency_overrides` são as **funções** `_get_*` definidas dentro
    de cada módulo de router: elas já são distintas por construção entre BCs, e um
    mapa por BC só criaria a oportunidade de duas entradas para a mesma chave.

    A forma escolhida — campos plurais — é equivalente em consequência a uma lista
    de `HttpWiring`, e nenhuma das duas atravessa a fronteira do composition root
    (concept §7 D5). A terceira forma possível, pendurar staff no router de
    identity, é estruturalmente proibida: faria um BC importar o adapter do outro.
    """

    routers: tuple[APIRouter, ...]
    register_error_handlers: tuple[Callable[[FastAPI], None], ...]
    dependency_overrides: dict[Callable[..., Any], Callable[..., Any]]
    # Stage 13.4: roda antes de toda rota dos routers acima; `None` desligado.
    write_gate: WriteGate | None


def wire_dependencies(  # noqa: PLR0915 — uma função por BC: issue #380
    settings: Settings | None = None,
    *,
    email_sender: EmailSender | None = None,
    engine: Engine | None = None,
) -> ApplicationDependencies:
    """Monta o grafo de dependências completo e devolve o contêiner.

    Chamado uma única vez na inicialização da aplicação (dentro de `create_app()`).
    Em testes, pode receber um `Settings` apontando para outro banco ou com outros
    TTLs — é o que torna o TTL observável como configuração (CA25).

    **Sem singleton global.** O `Engine` é criado aqui e vive dentro dos
    repositórios que o receberam; não há variável de módulo guardando conexão. Duas
    chamadas devolvem dois grafos independentes.

    `create_engine` **não abre conexão** (o pool é preguiçoso), então montar o grafo
    não exige banco no ar e o boot da aplicação não falha por causa de um Postgres
    que ainda está subindo.

    **`email_sender` é uma costura, não um atalho de teste.** Escolher a
    implementação de um port é literalmente o trabalho deste módulo; expor o
    parâmetro é o que permite ao teste e2e trocar **só** o envio de e-mail —
    exigência do ADR 0.0.0004 §Decision 7, "nada sai da máquina" — sem alcançar
    atributo privado de use case depois de montado, e sem construir um segundo
    grafo (com um segundo `Engine`) só para descartar o primeiro. O default
    continua sendo o adapter de produção desta Stage.

    `engine` serve a `wire_command_dependencies`, que monta mais um repositório sobre o mesmo.
    """
    cfg = settings or get_settings()
    engine = engine or build_engine(cfg.database_url)

    restaurants = PostgresRestaurantRepository(engine)
    units = PostgresUnitRepository(engine)
    users = PostgresUserRepository(engine)
    sessions = PostgresSessionRepository(engine)

    setup_tokens = PostgresPasswordSetupTokenRepository(engine)
    module_settings = PostgresModuleSettingsRepository(engine)
    # Stage 2.6 — a unidade de trabalho de identity sobre o MESMO `Engine` dos
    # repositórios acima: é chaveada por ele, e um repositório de outro engine
    # escreveria fora dela em silêncio (ADR 2.6.0001, concept 2.6 R7).
    identity_unit_of_work = PostgresUnitOfWork(engine)

    # Staff (Stage 3.3), sobre o **mesmo** `Engine` — não um novo. Os dois ports
    # se cruzam (L-JF3 consulta funcionário, L-E4 consulta função), e dois
    # `Engine` fariam a guarda de remoção e a validade referencial olharem para
    # pools distintos do mesmo banco sem ganho nenhum.
    staff_job_functions = PostgresJobFunctionRepository(engine)
    staff_employees = PostgresEmployeeRepository(engine)

    hasher = Argon2PasswordHasher()
    setup_token_issuer = Sha256SetupTokenIssuer()
    # `ConsoleSender` é o adapter desta Stage: escreve local, nada sai da máquina
    # (ADR 0.0.0004 §Decision 7). O provedor real (Resend, kickoff #7) entra na
    # 6.2 e é a troca de **uma linha** aqui — nenhum use case muda, porque todos
    # dependem do port `EmailSender`, não desta classe.
    # Fora de desenvolvimento e teste, sem sender injetado, o boot falha (#171).
    sender = (
        email_sender if email_sender is not None else ConsoleSender.for_environment(cfg.app_env)
    )
    token_issuer = JwtTokenIssuer(secret_key=cfg.jwt_secret_key, algorithm=cfg.jwt_algorithm)
    clock = SystemClock()
    id_generator = Uuid4Generator()

    # TTLs vêm da configuração, nunca de literal no corpo de use case
    # (concept §5 regra 12 — este número é a janela de revogação do produto).
    access_ttl = timedelta(minutes=cfg.access_token_ttl_minutes)
    refresh_ttl = timedelta(days=cfg.refresh_token_ttl_days)
    # Unidades diferentes de propósito — ver `Settings`: convite tolera dias de
    # atraso humano, redefinição de senha é emergência de minutos.
    invitation_ttl = timedelta(hours=cfg.invitation_token_ttl_hours)
    reset_ttl = timedelta(minutes=cfg.password_reset_token_ttl_minutes)
    # Stage 3.5 — o prazo do link entregue em mãos (canal `link` de R17). Distinto
    # do prazo do convite de propósito: o teste de wiring passa valores diferentes
    # para que trocar um pelo outro aqui não fique verde.
    handover_ttl = timedelta(hours=cfg.handover_link_ttl_hours)

    authorize_action = AuthorizeActionUseCase(users=users, units=units)

    guard = dependencies_module.IdentityGuard(
        token_issuer=token_issuer,
        authorize_action=authorize_action,
    )

    # O `AccessGuard` de staff (issue #47, ADR 0.0.0016): autoriza pela fachada
    # de acesso sobre o **mesmo** `AuthorizeActionUseCase` do guard das rotas de
    # identity, e autentica pelo **mesmo** `IdentityGuard` — não um segundo
    # grafo, não um segundo `Engine` (ADR 3.4.0001 §Implementation notes). CA15
    # assere as duas identidades de objeto: um segundo guard passaria em
    # qualquer teste de tipo e faria as duas bordas decidirem acesso sobre
    # estados diferentes. Este módulo só liga as peças — a tradução e a lei
    # L-AG3 moram no adapter.
    staff_access_guard = LocalAccessGuard(
        access=IdentityAccessFacade(authorize_action=authorize_action),
        authenticate_request=guard.authenticate_principal,
    )

    # Stage 3.5 — a fachada de identity e o gateway de staff sobre ela (ADR
    # 3.5.0001). Os seis use cases da fachada (os três de leitura são da 3.8, da 3.10
    # e da issue #322) recebem **os mesmos** `users`,
    # `restaurants`, `units`, `hasher`, `setup_tokens`, `sessions`, `sender` e
    # `clock` que servem as rotas de identity: um grafo, um `Engine`. O gateway
    # é o único módulo de staff que importa identity, e importa só a fachada.
    identity_facade = IdentityFacade(
        provision_account=ProvisionAccountUseCase(
            users=users,
            restaurants=restaurants,
            units=units,
            hasher=hasher,
            tokens=setup_tokens,
            token_issuer=setup_token_issuer,
            id_generator=id_generator,
            clock=clock,
            invitation_ttl=invitation_ttl,
            handover_ttl=handover_ttl,
            base_url=cfg.app_base_url,
            unit_of_work=identity_unit_of_work,
        ),
        send_invitation=SendInvitationUseCase(email_sender=sender),
        revoke_all_sessions=RevokeAllSessionsUseCase(sessions=sessions, clock=clock),
        get_account_role=GetAccountRoleUseCase(users=users),
        find_account_by_email=FindAccountByEmailUseCase(users=users),
        get_login_emails=GetLoginEmailsUseCase(users=users),
    )
    staff_identity_gateway = LocalIdentityGateway(identity_facade)

    # Scheduling (Stage 4.4): os dois repositórios sobre o **mesmo** `Engine`, e o
    # `StaffReadPort` sobre a fachada de leitura de staff montada sobre as **mesmas**
    # instâncias de repositório de staff que servem as rotas de staff — um grafo, não dois.
    scheduling_schedules = PostgresScheduleRepository(engine)
    scheduling_settings = PostgresScheduleConfigRepository(engine)
    scheduling_staff_read = LocalStaffReadAdapter(
        StaffReadFacade(employees=staff_employees, job_functions=staff_job_functions)
    )
    # Stage 4.5 (ADR 4.5.0003): o `AccessGuard` de scheduling sobre a fachada de acesso
    # montada sobre o **mesmo** `AuthorizeActionUseCase`, e autenticando pelo **mesmo**
    # `IdentityGuard` das rotas de identity e de staff — uma decisão de acesso, não três.
    scheduling_access_guard = SchedulingLocalAccessGuard(
        access=IdentityAccessFacade(authorize_action=authorize_action),
        authenticate_request=guard.authenticate_principal,
    )

    # Catalog (Stage 9.1): o repositório sobre o **mesmo** `Engine`, e o `AccessGuard` sobre a
    # mesma decisão de acesso e a mesma autenticação dos outros BCs.
    catalog_products = PostgresProductRepository(engine)
    catalog_menu = PostgresMenuRepository(engine)
    catalog_access_guard = CatalogLocalAccessGuard(
        access=IdentityAccessFacade(authorize_action=authorize_action),
        authenticate_request=guard.authenticate_principal,
    )

    # O nome de quem lançou, lido por inventory, ordering e pos (issue #437, ADR 0.0.0039).
    account_names = IdentityAccountNameFacade(ReadAccountNamesUseCase(users=users))
    inventory_authors = InventoryLocalAuthorNames(account_names)
    ordering_authors = OrderingLocalAuthorNames(account_names)
    pos_authors = PosLocalAuthorNames(account_names)

    # Inventory (Stage 9.2): os dois repositórios sobre o **mesmo** `Engine`, e o `AccessGuard`
    # sobre o **mesmo** `AuthorizeActionUseCase` e o **mesmo** `IdentityGuard` dos outros BCs.
    inventory_ingredients = PostgresIngredientRepository(engine)
    # Ponto de reposição (Stage 9.7): o aviso ouve todo repositório que lança no livro (L-SE7).
    inventory_points = PostgresReorderPointRepository(engine)
    inventory_alerts = PostgresStockAlertRepository(engine)
    inventory_notifier = ReplenishmentNotifier(
        points=inventory_points,
        alerts=inventory_alerts,
        ingredients=inventory_ingredients,
        audience=LocalAlertAudienceDirectory(
            IdentityAudienceFacade(ReadUnitAudienceUseCase(users=users, units=units))
        ),
        email_sender=sender,
    )
    inventory_entries = PostgresStockEntryRepository(engine, inventory_notifier.entries_recorded)
    inventory_access_guard = InventoryLocalAccessGuard(
        access=IdentityAccessFacade(authorize_action=authorize_action),
        authenticate_request=guard.authenticate_principal,
    )
    # Ficha técnica (Stage 9.5): o produto vem da fachada de catalog, sobre a **mesma** instância
    # de repositório das rotas de catalog.
    inventory_recipes = PostgresRecipeRepository(engine)
    inventory_products = LocalProductReadAdapter(
        CatalogReadFacade(products=catalog_products, menu=catalog_menu)
    )

    # Pos (Stage 10.1): o repositório da venda e o `AccessGuard`, sobre os mesmos `Engine`,
    # `AuthorizeActionUseCase` e `IdentityGuard` dos outros BCs.
    pos_sales = PostgresSalesDayRepository(engine)
    pos_access_guard = PosLocalAccessGuard(
        access=IdentityAccessFacade(authorize_action=authorize_action),
        authenticate_request=guard.authenticate_principal,
    )
    # A ligação com o PDV (Stage 10.3): a cifra lê as chaves do servidor aqui, e a malformada
    # derruba o boot; sem nenhuma, só a ligação fica de fora (ADR 10.3.0001).
    pos_credentials = PostgresPosCredentialRepository(
        engine, CredentialCipher(cfg.pos_credential_keys.get_secret_value())
    )
    pos_shop_links = PostgresShopLinkRepository(engine)
    pos_timezones = PosLocalUnitTimezoneReader(
        IdentityUnitFacade(get_unit_timezone=GetUnitTimezoneUseCase(units=units))
    )
    pos_feed = EyemobileSalesFeed(EyemobileClient(base_url=cfg.eyemobile_base_url))
    # Catalog lê os produtos do PDV pela fachada de pos (Stage 10.5), com as mesmas chaves e o
    # mesmo cliente da sincronização.
    catalog_pos_products = LocalPosProductReader(
        PosProductFacade(credentials=pos_credentials, feed=pos_feed)
    )

    # Ordering (Stage 11.2): os três repositórios sobre o **mesmo** `Engine`, e o `AccessGuard`
    # sobre a mesma decisão de acesso dos outros BCs.
    ordering_tables = PostgresDiningTableRepository(engine)
    ordering_services = PostgresTableServiceRepository(engine)
    ordering_orders = PostgresOrderRepository(engine)
    ordering_codes = RandomTableCodeGenerator()
    ordering_access_guard = OrderingLocalAccessGuard(
        access=IdentityAccessFacade(authorize_action=authorize_action),
        authenticate_request=guard.authenticate_principal,
    )

    # O cliente na mesa (Stage 11.4): o cardápio da fachada de catalog, sobre os **mesmos**
    # repositórios das rotas dele, e a entrada pelo código da mesa. O limitador é um só para as
    # três rotas: é ele que guarda a contagem.
    ordering_menu = LocalMenu(CatalogReadFacade(products=catalog_products, menu=catalog_menu))
    # O caixa (Stage 11.5): o código do produto em catalog e o envio pela fachada de pos, com as
    # mesmas chaves e ligações das rotas dele.
    ordering_submissions = PostgresTillSubmissionRepository(engine)
    ordering_product_codes = LocalProductCodes(
        CatalogReadFacade(products=catalog_products, menu=catalog_menu)
    )
    ordering_till = LocalTill(
        PosOrderFacade(
            credentials=pos_credentials,
            links=pos_shop_links,
            intake=EyemobileOrderIntake(EyemobileClient(base_url=cfg.eyemobile_base_url), clock),
            enabled=cfg.pos_order_sending_enabled,
        )
    )

    # Billing (Stage 13.2): o repositório sobre o **mesmo** `Engine`, o `AccessGuard` sobre a
    # mesma decisão de acesso, e os restaurantes pela fachada de identity, sobre os **mesmos**
    # repositórios das rotas dela. O plano é a configuração, conferida pelo domínio no boot.
    billing_subscriptions = PostgresSubscriptionRepository(engine)
    billing_restaurants = LocalRestaurantDirectory(
        IdentityRestaurantFacade(ReadRestaurantDirectoryUseCase(restaurants, units))
    )
    billing_plan = Plan(
        unit_price=Money(cfg.billing_unit_price) if cfg.billing_unit_price is not None else None,
        trial_days=cfg.billing_trial_days,
        overdue_grace_days=cfg.billing_overdue_grace_days,
        blocks_writes=cfg.billing_blocks_writes,
    )
    billing_access_guard = BillingLocalAccessGuard(
        access=IdentityAccessFacade(authorize_action=authorize_action),
        authenticate_request=guard.authenticate_principal,
    )
    # Stage 13.3: sem a credencial do Asaas não há provedor. Só uma das duas variáveis é recusada
    # no boot, em `deployment_guard.py`.
    billing_charges = PostgresChargeRepository(engine)
    billing_provider = (
        AsaasPaymentProvider(AsaasClient(cfg.asaas_api_key.get_secret_value()))
        if cfg.asaas_api_key is not None
        else None
    )

    # Stage 13.4: o restaurante é o do token, lido pelo **mesmo** guard das rotas, e quem responde
    # se ele grava é billing. Desligado, não existe porta: nem a leitura da assinatura acontece.
    billing_write_access = BillingWriteAccessFacade(
        BillingReadFacade(billing_subscriptions, billing_plan, clock)
    )
    # A mesma resposta para o pedido do cliente na mesa, que chega sem token (Stage 11.4).
    ordering_table_access = TableAccess(
        tables=ordering_tables,
        modules=LocalModuleSwitch(
            IdentityModuleFacade(
                read_module_settings=ReadModuleSettingsUseCase(module_settings=module_settings)
            )
        ),
        permit=LocalWritePermit(billing_write_access),
        limiter=InMemoryRequestLimiter(),
        limits=PublicLimits(
            per_origin=cfg.table_ordering_origin_limit,
            refused_per_origin=cfg.table_ordering_refused_limit,
            per_table=cfg.table_ordering_table_limit,
            orders_per_table=cfg.table_ordering_order_limit,
        ),
    )

    def confirm_restaurant_account(request: Request) -> None:
        """401 se a conta não vale mais. A permissão é a que todo papel do restaurante detém."""
        actor = guard.authenticate(request)
        guard.authorize(actor, Permission.VIEW_MODULE_SETTINGS, tenant_id=actor.claims.tenant_id)

    billing_write_gate = (
        WriteGate(
            tenant_of=lambda request: guard.authenticate_principal(request).tenant_id,
            accepts_writes=billing_write_access.accepts_writes,
            confirm_account=confirm_restaurant_account,
            refusal=SubscriptionReadOnlyError,
        )
        if billing_plan.blocks_writes
        else None
    )

    # Timeclock (Stage 7.4): três repositórios sobre o **mesmo** `Engine`, o relógio do RHiD sobre
    # as fontes da configuração, e um gateway por vizinho lido (ADR 7.4.0002), cada um sobre a
    # fachada do vizinho e os **mesmos** repositórios que servem as rotas dele.
    timeclock_catalog = ConfiguredSources.from_declarations(cfg.timeclock_sources)
    timeclock_source = RhidTimeRecordSource(
        client=RhidClient(timeout_seconds=_RHID_TIMEOUT_SECONDS, attempts=_RHID_ATTEMPTS),
        resolve_config=timeclock_catalog.resolve,
        person_key=timeclock_catalog.person_key(cfg.timeclock_person_key),
        page_limit=_RHID_PAGE_LIMIT,
    )
    timeclock_records = PostgresTimeRecordRepository(engine)
    timeclock_links = PostgresClockPersonLinkRepository(engine)
    timeclock_config = PostgresToleranceConfigRepository(engine)
    # Uma `IdentityUnitFacade` só (ADR 4.1.0005), lida por timeclock e delivery.
    # Inventory também a lê, na baixa pela venda do dia (Stage 9.6).
    unit_timezones = IdentityUnitFacade(get_unit_timezone=GetUnitTimezoneUseCase(units=units))
    timeclock_timezones = LocalUnitTimezone(unit_timezones)
    timeclock_staff = TimeclockLocalStaffReadAdapter(
        StaffReadFacade(employees=staff_employees, job_functions=staff_job_functions)
    )
    timeclock_schedule = LocalScheduleReadAdapter(
        ScheduleReadFacade(schedules=scheduling_schedules, config=scheduling_settings)
    )
    timeclock_access_guard = TimeclockLocalAccessGuard(
        access=IdentityAccessFacade(authorize_action=authorize_action),
        authenticate_request=guard.authenticate_principal,
    )

    # Hub (Stages 8.1 e 8.2): não tem banco. Lê os quatro vizinhos pelas fachadas (ADR 8.1.0001), e
    # o ponto e a conta do ator pelos **mesmos** use cases que servem as rotas deles.
    timeclock_get_attendance = GetAttendanceUseCase(
        schedule=timeclock_schedule,
        staff=timeclock_staff,
        records=timeclock_records,
        links=timeclock_links,
        catalog=timeclock_catalog,
        config=timeclock_config,
        timezones=timeclock_timezones,
        guard=timeclock_access_guard,
    )
    identity_get_my_account = GetMyAccountUseCase(users=users, restaurants=restaurants, units=units)
    hub_access_guard = HubLocalAccessGuard(
        access=IdentityAccessFacade(authorize_action=authorize_action),
        authenticate_request=guard.authenticate_principal,
    )
    hub_get_hub_overview = GetHubOverviewUseCase(
        schedule=HubLocalScheduleReadAdapter(
            ScheduleReadFacade(schedules=scheduling_schedules, config=scheduling_settings)
        ),
        staff=HubLocalStaffReadAdapter(
            StaffReadFacade(employees=staff_employees, job_functions=staff_job_functions)
        ),
        attendance=LocalAttendanceReadAdapter(AttendanceReadFacade(timeclock_get_attendance)),
        units=LocalUnitDirectory(
            IdentityVisibleUnitsFacade(get_my_account=identity_get_my_account)
        ),
        guard=hub_access_guard,
    )

    # Delivery (Stage 12.2): os dois repositórios sobre o **mesmo** `Engine`, o `AccessGuard` como
    # o dos outros BCs, e o fuso da unidade lido de identity, sobre o mesmo repositório de unidades.
    delivery_couriers = PostgresCourierRepository(engine)
    delivery_deliveries = PostgresDeliveryRepository(engine)
    delivery_runs = PostgresDeliveryRunRepository(engine)
    delivery_access_guard = DeliveryLocalAccessGuard(
        access=IdentityAccessFacade(authorize_action=authorize_action),
        authenticate_request=guard.authenticate_principal,
    )
    delivery_timezones = LocalUnitTimezoneReader(unit_timezones)
    # O link do entregador (Stage 12.4), com contagem própria: a de ordering tem as chaves dela.
    delivery_links = PostgresCourierLinkRepository(engine)
    delivery_link_issuer = Sha256CourierLinkIssuer()
    delivery_courier_access = CourierAccess(
        links=delivery_links,
        runs=delivery_runs,
        issuer=delivery_link_issuer,
        limiter=InMemoryRequestLimiter(),
        limits=CourierLimits(
            per_origin=cfg.courier_link_origin_limit,
            refused_per_origin=cfg.courier_link_refused_limit,
            per_run=cfg.courier_link_run_limit,
        ),
    )
    # Os pedidos do PDV (Stage 12.5), pela fachada de pos, com as chaves e a loja da unidade.
    delivery_pos_orders = LocalPosOrderReader(
        PosDeliveryOrderFacade(
            credentials=pos_credentials,
            links=pos_shop_links,
            feed=EyemobileDeliveryOrders(EyemobileClient(base_url=cfg.eyemobile_base_url)),
        )
    )

    # Nota de compra (Stage 9.4): os repositórios sobre o mesmo `Engine`, e o leitor do XML.
    inventory_invoices = PostgresInvoiceRepository(engine, inventory_notifier.entries_recorded)
    inventory_links = PostgresSupplierItemLinkRepository(engine)
    inventory_invoice_reader = XmlInvoiceReader()

    # Cadastro público (Stage 13.5): os cadastros sobre o **mesmo** `Engine`, e a conta do dono pela
    # fachada de identity, sobre os **mesmos** repositórios e a mesma unidade de trabalho das rotas
    # dela.
    billing_signups = PostgresSignupRepository(engine)
    billing_signup_links = Sha256SignupLinkIssuer()
    billing_owner_accounts = LocalOwnerAccounts(
        IdentitySignupFacade(
            check_email=CheckEmailRegisteredUseCase(users=users),
            open_restaurant=OpenRestaurantUseCase(
                restaurants=restaurants,
                users=users,
                hasher=hasher,
                tokens=setup_tokens,
                token_issuer=setup_token_issuer,
                id_generator=id_generator,
                clock=clock,
                invitation_ttl=invitation_ttl,
                base_url=cfg.app_base_url,
                unit_of_work=identity_unit_of_work,
            ),
        )
    )

    # Baixa pela venda do dia (Stage 9.6): a venda vem da fachada de pos, sobre a **mesma**
    # instância de repositório das rotas de pos, e o fuso, da fachada da unidade.
    inventory_sales = LocalSalesReadAdapter(SalesReadFacade(sales=pos_sales))
    inventory_timezones = InventoryUnitTimezoneReader(unit_timezones)
    inventory_depletions = PostgresSalesDepletionRepository(
        engine, inventory_notifier.entries_recorded
    )

    return ApplicationDependencies(
        identity_authenticate_user=AuthenticateUserUseCase(
            users=users,
            sessions=sessions,
            hasher=hasher,
            token_issuer=token_issuer,
            id_generator=id_generator,
            clock=clock,
            access_token_ttl=access_ttl,
            refresh_token_ttl=refresh_ttl,
            # Uma contagem para o login e outra para a redefinição (ADR 0.0.0038).
            attempts=AttemptGate(
                InMemoryRequestLimiter(),
                AttemptLimits(
                    per_origin=cfg.login_origin_limit, per_account=cfg.login_account_limit
                ),
            ),
        ),
        identity_refresh_session=RefreshSessionUseCase(
            users=users,
            sessions=sessions,
            token_issuer=token_issuer,
            id_generator=id_generator,
            clock=clock,
            access_token_ttl=access_ttl,
            refresh_token_ttl=refresh_ttl,
            unit_of_work=identity_unit_of_work,
        ),
        identity_revoke_session=RevokeSessionUseCase(
            sessions=sessions, token_issuer=token_issuer, clock=clock
        ),
        identity_provision_restaurant=ProvisionRestaurantUseCase(
            restaurants=restaurants,
            users=users,
            hasher=hasher,
            tokens=setup_tokens,
            token_issuer=setup_token_issuer,
            email_sender=sender,
            id_generator=id_generator,
            clock=clock,
            invitation_ttl=invitation_ttl,
            base_url=cfg.app_base_url,
            unit_of_work=identity_unit_of_work,
            authorizer=authorize_action,
        ),
        identity_create_unit=CreateUnitUseCase(
            units=units,
            restaurants=restaurants,
            id_generator=id_generator,
            authorizer=authorize_action,
        ),
        identity_update_unit=UpdateUnitUseCase(
            units=units, unit_of_work=identity_unit_of_work, authorizer=authorize_action
        ),
        identity_get_my_account=identity_get_my_account,
        identity_change_my_name=ChangeMyNameUseCase(users=users),
        identity_start_impersonation=StartImpersonationUseCase(
            users=users,
            restaurants=restaurants,
            sessions=sessions,
            token_issuer=token_issuer,
            id_generator=id_generator,
            clock=clock,
            access_token_ttl=access_ttl,
            refresh_token_ttl=refresh_ttl,
            authorizer=authorize_action,
        ),
        identity_list_platform_restaurants=ListPlatformRestaurantsUseCase(
            restaurants=restaurants,
            units=units,
            users=users,
            tokens=setup_tokens,
            authorizer=authorize_action,
        ),
        identity_create_user=CreateUserUseCase(
            users=users,
            restaurants=restaurants,
            units=units,
            hasher=hasher,
            id_generator=id_generator,
            authorizer=authorize_action,
        ),
        identity_list_users=ListUsersUseCase(
            users=users, tokens=setup_tokens, authorizer=authorize_action
        ),
        identity_update_user_access=UpdateUserAccessUseCase(
            users=users,
            units=units,
            sessions=sessions,
            tokens=setup_tokens,
            clock=clock,
            unit_of_work=identity_unit_of_work,
            authorizer=authorize_action,
        ),
        identity_change_account_status=ChangeAccountStatusUseCase(
            users=users,
            sessions=sessions,
            tokens=setup_tokens,
            clock=clock,
            unit_of_work=identity_unit_of_work,
            authorizer=authorize_action,
        ),
        identity_invite_user=InviteUserUseCase(
            users=users,
            restaurants=restaurants,
            units=units,
            hasher=hasher,
            tokens=setup_tokens,
            token_issuer=setup_token_issuer,
            email_sender=sender,
            id_generator=id_generator,
            clock=clock,
            invitation_ttl=invitation_ttl,
            base_url=cfg.app_base_url,
            unit_of_work=identity_unit_of_work,
            authorizer=authorize_action,
        ),
        # Stage 2.7 — o convite de dono pela plataforma, com o **mesmo**
        # `AuthorizeActionUseCase` do guard das rotas e da fachada de acesso: uma
        # decisão, não duas (ADR 2.7.0001 §Decision 2).
        identity_invite_owner=InviteOwnerUseCase(
            users=users,
            restaurants=restaurants,
            hasher=hasher,
            tokens=setup_tokens,
            token_issuer=setup_token_issuer,
            email_sender=sender,
            id_generator=id_generator,
            clock=clock,
            invitation_ttl=invitation_ttl,
            base_url=cfg.app_base_url,
            unit_of_work=identity_unit_of_work,
            authorizer=authorize_action,
        ),
        identity_correct_owner_email=CorrectOwnerEmailUseCase(
            users=users,
            tokens=setup_tokens,
            token_issuer=setup_token_issuer,
            email_sender=sender,
            id_generator=id_generator,
            clock=clock,
            invitation_ttl=invitation_ttl,
            base_url=cfg.app_base_url,
            unit_of_work=identity_unit_of_work,
            authorizer=authorize_action,
        ),
        identity_reissue_setup_link=ReissueSetupLinkUseCase(
            users=users,
            tokens=setup_tokens,
            token_issuer=setup_token_issuer,
            id_generator=id_generator,
            clock=clock,
            handover_ttl=handover_ttl,
            base_url=cfg.app_base_url,
            unit_of_work=identity_unit_of_work,
            authorizer=authorize_action,
        ),
        identity_request_password_reset=RequestPasswordResetUseCase(
            users=users,
            tokens=setup_tokens,
            token_issuer=setup_token_issuer,
            email_sender=sender,
            id_generator=id_generator,
            clock=clock,
            reset_ttl=reset_ttl,
            base_url=cfg.app_base_url,
            unit_of_work=identity_unit_of_work,
            attempts=AttemptGate(
                InMemoryRequestLimiter(),
                AttemptLimits(
                    per_origin=cfg.password_reset_origin_limit,
                    per_account=cfg.password_reset_account_limit,
                ),
            ),
        ),
        identity_set_password_with_token=SetPasswordWithTokenUseCase(
            users=users,
            sessions=sessions,
            tokens=setup_tokens,
            token_issuer=setup_token_issuer,
            hasher=hasher,
            clock=clock,
            unit_of_work=identity_unit_of_work,
        ),
        identity_authorize_action=authorize_action,
        identity_guard=guard,
        identity_get_module_settings=GetModuleSettingsUseCase(
            module_settings=module_settings, authorizer=authorize_action
        ),
        identity_update_module_settings=UpdateModuleSettingsUseCase(
            module_settings=module_settings, authorizer=authorize_action
        ),
        staff_create_job_function=CreateJobFunctionUseCase(
            job_functions=staff_job_functions, id_generator=id_generator, guard=staff_access_guard
        ),
        staff_rename_job_function=RenameJobFunctionUseCase(
            job_functions=staff_job_functions, guard=staff_access_guard
        ),
        staff_delete_job_function=DeleteJobFunctionUseCase(
            job_functions=staff_job_functions, employees=staff_employees, guard=staff_access_guard
        ),
        staff_list_job_functions=ListJobFunctionsUseCase(
            job_functions=staff_job_functions, guard=staff_access_guard
        ),
        staff_set_job_function_units=SetJobFunctionUnitsUseCase(
            job_functions=staff_job_functions, employees=staff_employees, guard=staff_access_guard
        ),
        staff_create_employee=CreateEmployeeUseCase(
            employees=staff_employees,
            job_functions=staff_job_functions,
            id_generator=id_generator,
            guard=staff_access_guard,
        ),
        staff_rename_employee=RenameEmployeeUseCase(
            employees=staff_employees, guard=staff_access_guard
        ),
        staff_list_employees=ListEmployeesUseCase(
            employees=staff_employees, guard=staff_access_guard
        ),
        staff_delete_employee=DeleteEmployeeUseCase(
            employees=staff_employees, guard=staff_access_guard
        ),
        staff_assign_job_functions=AssignJobFunctionsUseCase(
            employees=staff_employees, job_functions=staff_job_functions, guard=staff_access_guard
        ),
        staff_change_workload_profile=ChangeWorkloadProfileUseCase(
            employees=staff_employees, guard=staff_access_guard
        ),
        staff_declare_shift_preference=DeclareShiftPreferenceUseCase(
            employees=staff_employees, guard=staff_access_guard
        ),
        staff_register_unavailability=RegisterUnavailabilityUseCase(
            employees=staff_employees, guard=staff_access_guard
        ),
        staff_remove_unavailability=RemoveUnavailabilityUseCase(
            employees=staff_employees, guard=staff_access_guard
        ),
        staff_deactivate_employee=DeactivateEmployeeUseCase(
            employees=staff_employees, gateway=staff_identity_gateway, guard=staff_access_guard
        ),
        staff_reactivate_employee=ReactivateEmployeeUseCase(
            employees=staff_employees, guard=staff_access_guard
        ),
        staff_copy_employee_to_unit=CopyEmployeeToUnitUseCase(
            employees=staff_employees,
            job_functions=staff_job_functions,
            id_generator=id_generator,
            guard=staff_access_guard,
        ),
        staff_create_login_for_employee=CreateLoginForEmployeeUseCase(
            employees=staff_employees, gateway=staff_identity_gateway, guard=staff_access_guard
        ),
        staff_relink_login=RelinkLoginUseCase(
            employees=staff_employees, gateway=staff_identity_gateway, guard=staff_access_guard
        ),
        staff_unlink_login=UnlinkLoginUseCase(
            employees=staff_employees, gateway=staff_identity_gateway, guard=staff_access_guard
        ),
        staff_link_existing_login=LinkExistingLoginUseCase(
            employees=staff_employees, gateway=staff_identity_gateway, guard=staff_access_guard
        ),
        staff_access_guard=staff_access_guard,
        staff_identity_gateway=staff_identity_gateway,
        scheduling_create_schedule=CreateScheduleUseCase(
            schedules=scheduling_schedules,
            config=scheduling_settings,
            ids=id_generator,
            clock=clock,
            guard=scheduling_access_guard,
        ),
        scheduling_get_schedule=GetScheduleUseCase(
            schedules=scheduling_schedules,
            config=scheduling_settings,
            staff=scheduling_staff_read,
            guard=scheduling_access_guard,
        ),
        scheduling_evaluate_schedule=EvaluateScheduleUseCase(
            schedules=scheduling_schedules,
            config=scheduling_settings,
            staff=scheduling_staff_read,
            guard=scheduling_access_guard,
        ),
        scheduling_publish_schedule=PublishScheduleUseCase(
            schedules=scheduling_schedules,
            config=scheduling_settings,
            staff=scheduling_staff_read,
            clock=clock,
            guard=scheduling_access_guard,
            # Stage 4.6 (ADR 4.6.0001): o aviso da publicação, pelo **mesmo** sender dos
            # convites, aos e-mails de login lidos pela **mesma** fachada de identity que
            # serve o gateway de staff (issue #322; até ali, um chamável sobre `users`).
            login_emails=LocalLoginEmailDirectory(identity_facade),
            email_sender=sender,
            # Stage 4.7 (ADR 4.7.0001): o link do aviso, na mesma base dos convites.
            base_url=cfg.app_base_url,
        ),
        scheduling_get_calendar=GetCalendarUseCase(
            schedules=scheduling_schedules,
            staff=scheduling_staff_read,
            guard=scheduling_access_guard,
        ),
        scheduling_list_past_schedules=ListPastSchedulesUseCase(
            schedules=scheduling_schedules, guard=scheduling_access_guard
        ),
        scheduling_get_my_schedule=GetMyScheduleUseCase(
            schedules=scheduling_schedules,
            staff=scheduling_staff_read,
            guard=scheduling_access_guard,
        ),
        scheduling_get_scheduling_settings=GetSchedulingSettingsUseCase(
            config=scheduling_settings, guard=scheduling_access_guard
        ),
        scheduling_update_scheduling_settings=UpdateSchedulingSettingsUseCase(
            config=scheduling_settings, guard=scheduling_access_guard
        ),
        scheduling_preview_autofill=PreviewAutofillUseCase(
            schedules=scheduling_schedules,
            config=scheduling_settings,
            staff=scheduling_staff_read,
            ids=id_generator,
            # A heurística da v1 (ADR 5.1.0001); um solver entraria aqui.
            strategy=GreedyFairnessStrategy(),
            guard=scheduling_access_guard,
        ),
        scheduling_access_guard=scheduling_access_guard,
        catalog_create_product=CreateProductUseCase(
            products=catalog_products, guard=catalog_access_guard, id_generator=id_generator
        ),
        catalog_list_products=ListProductsUseCase(
            products=catalog_products, guard=catalog_access_guard
        ),
        catalog_update_product=UpdateProductUseCase(
            products=catalog_products, guard=catalog_access_guard
        ),
        catalog_edit_menu_item=EditMenuItemUseCase(
            products=catalog_products, menu=catalog_menu, guard=catalog_access_guard
        ),
        catalog_get_unit_menu=GetUnitMenuUseCase(menu=catalog_menu, guard=catalog_access_guard),
        catalog_list_menu_items=ListMenuItemsUseCase(
            products=catalog_products, menu=catalog_menu, guard=catalog_access_guard
        ),
        catalog_set_sold_out=SetSoldOutUseCase(
            products=catalog_products, menu=catalog_menu, guard=catalog_access_guard
        ),
        catalog_import_pos_products=ImportPosProductsUseCase(
            products=catalog_products, guard=catalog_access_guard, id_generator=id_generator
        ),
        catalog_preview_pos_import=PreviewPosImportUseCase(
            products=catalog_products,
            pos_products=catalog_pos_products,
            guard=catalog_access_guard,
        ),
        catalog_access_guard=catalog_access_guard,
        inventory_create_ingredient=CreateIngredientUseCase(
            ingredients=inventory_ingredients,
            ids=id_generator,
            guard=inventory_access_guard,
        ),
        inventory_delete_ingredient=DeleteIngredientUseCase(
            ingredients=inventory_ingredients,
            products=inventory_products,
            guard=inventory_access_guard,
        ),
        inventory_list_stock=ListStockUseCase(
            ingredients=inventory_ingredients,
            entries=inventory_entries,
            guard=inventory_access_guard,
        ),
        inventory_list_stock_entries=ListStockEntriesUseCase(
            ingredients=inventory_ingredients,
            entries=inventory_entries,
            authors=inventory_authors,
            guard=inventory_access_guard,
        ),
        inventory_record_count=RecordCountUseCase(
            ingredients=inventory_ingredients,
            entries=inventory_entries,
            clock=clock,
            guard=inventory_access_guard,
        ),
        inventory_record_loss=RecordLossUseCase(
            ingredients=inventory_ingredients,
            entries=inventory_entries,
            clock=clock,
            guard=inventory_access_guard,
        ),
        inventory_record_receipt=RecordReceiptUseCase(
            ingredients=inventory_ingredients,
            entries=inventory_entries,
            clock=clock,
            guard=inventory_access_guard,
        ),
        inventory_rename_ingredient=RenameIngredientUseCase(
            ingredients=inventory_ingredients,
            guard=inventory_access_guard,
        ),
        inventory_reverse_entry=ReverseEntryUseCase(
            ingredients=inventory_ingredients,
            entries=inventory_entries,
            clock=clock,
            guard=inventory_access_guard,
        ),
        inventory_get_recipe=GetRecipeUseCase(
            recipes=inventory_recipes,
            ingredients=inventory_ingredients,
            products=inventory_products,
            guard=inventory_access_guard,
        ),
        inventory_list_products_without_recipe=ListProductsWithoutRecipeUseCase(
            recipes=inventory_recipes,
            products=inventory_products,
            guard=inventory_access_guard,
        ),
        inventory_save_recipe=SaveRecipeUseCase(
            recipes=inventory_recipes,
            ingredients=inventory_ingredients,
            products=inventory_products,
            guard=inventory_access_guard,
        ),
        inventory_access_guard=inventory_access_guard,
        pos_import_sales_file=ImportSalesFileUseCase(
            sales=pos_sales, clock=clock, guard=pos_access_guard
        ),
        pos_read_sales_day=ReadSalesDayUseCase(
            sales=pos_sales, authors=pos_authors, guard=pos_access_guard
        ),
        pos_read_sales_month=ReadSalesMonthUseCase(sales=pos_sales, guard=pos_access_guard),
        pos_delete_pos_credentials=DeletePosCredentialsUseCase(
            credentials=pos_credentials, guard=pos_access_guard
        ),
        pos_link_unit_shop=LinkUnitShopUseCase(
            credentials=pos_credentials,
            links=pos_shop_links,
            feed=pos_feed,
            clock=clock,
            guard=pos_access_guard,
        ),
        pos_list_pos_shops=ListPosShopsUseCase(
            credentials=pos_credentials, feed=pos_feed, guard=pos_access_guard
        ),
        pos_read_pos_connection=ReadPosConnectionUseCase(
            credentials=pos_credentials, links=pos_shop_links, guard=pos_access_guard
        ),
        pos_save_pos_credentials=SavePosCredentialsUseCase(
            credentials=pos_credentials, clock=clock, guard=pos_access_guard
        ),
        pos_sync_sales=SyncSalesUseCase(
            credentials=pos_credentials,
            links=pos_shop_links,
            timezones=pos_timezones,
            feed=pos_feed,
            sales=pos_sales,
            clock=clock,
            guard=pos_access_guard,
        ),
        pos_list_linked_units=ListLinkedUnitsUseCase(links=pos_shop_links),
        pos_sync_recent_sales=SyncRecentSalesUseCase(
            credentials=pos_credentials,
            links=pos_shop_links,
            timezones=pos_timezones,
            feed=pos_feed,
            sales=pos_sales,
            clock=clock,
            guard=pos_access_guard,
        ),
        pos_unlink_unit_shop=UnlinkUnitShopUseCase(links=pos_shop_links, guard=pos_access_guard),
        pos_access_guard=pos_access_guard,
        ordering_change_order_status=ChangeOrderStatusUseCase(
            orders=ordering_orders,
            clock=clock,
            guard=ordering_access_guard,
        ),
        ordering_close_table_service=CloseTableServiceUseCase(
            services=ordering_services,
            clock=clock,
            guard=ordering_access_guard,
        ),
        ordering_create_table=CreateTableUseCase(
            tables=ordering_tables,
            codes=ordering_codes,
            ids=id_generator,
            guard=ordering_access_guard,
        ),
        ordering_get_table_service=GetTableServiceUseCase(
            services=ordering_services,
            tables=ordering_tables,
            orders=ordering_orders,
            authors=ordering_authors,
            guard=ordering_access_guard,
        ),
        ordering_list_kitchen_queue=ListKitchenQueueUseCase(
            orders=ordering_orders,
            tables=ordering_tables,
            authors=ordering_authors,
            guard=ordering_access_guard,
        ),
        ordering_list_tables=ListTablesUseCase(
            tables=ordering_tables,
            services=ordering_services,
            guard=ordering_access_guard,
        ),
        ordering_open_table_service=OpenTableServiceUseCase(
            services=ordering_services,
            ids=id_generator,
            clock=clock,
            guard=ordering_access_guard,
        ),
        ordering_place_order=PlaceOrderUseCase(
            orders=ordering_orders,
            menu=ordering_menu,
            ids=id_generator,
            clock=clock,
            till=ordering_till,
            guard=ordering_access_guard,
        ),
        ordering_rotate_table_code=RotateTableCodeUseCase(
            tables=ordering_tables,
            codes=ordering_codes,
            guard=ordering_access_guard,
        ),
        ordering_update_table=UpdateTableUseCase(
            tables=ordering_tables,
            guard=ordering_access_guard,
        ),
        ordering_access_guard=ordering_access_guard,
        ordering_get_customer_menu=GetCustomerMenuUseCase(
            access=ordering_table_access,
            services=ordering_services,
            menu=ordering_menu,
        ),
        ordering_get_customer_orders=GetCustomerOrdersUseCase(
            access=ordering_table_access,
            services=ordering_services,
            orders=ordering_orders,
        ),
        ordering_place_customer_order=PlaceCustomerOrderUseCase(
            access=ordering_table_access,
            services=ordering_services,
            orders=ordering_orders,
            menu=ordering_menu,
            ids=id_generator,
            clock=clock,
            till=ordering_till,
        ),
        ordering_get_till_sending=GetTillSendingUseCase(
            till=ordering_till, guard=ordering_access_guard
        ),
        ordering_hold_till_order=HoldTillOrderUseCase(
            submissions=ordering_submissions,
            orders=ordering_orders,
            guard=ordering_access_guard,
        ),
        ordering_list_till_orders=ListTillOrdersUseCase(
            submissions=ordering_submissions,
            orders=ordering_orders,
            tables=ordering_tables,
            product_codes=ordering_product_codes,
            clock=clock,
            guard=ordering_access_guard,
        ),
        ordering_resend_till_order=ResendTillOrderUseCase(
            submissions=ordering_submissions,
            orders=ordering_orders,
            clock=clock,
            guard=ordering_access_guard,
        ),
        ordering_settle_till_order=SettleTillOrderUseCase(
            submissions=ordering_submissions,
            orders=ordering_orders,
            clock=clock,
            guard=ordering_access_guard,
        ),
        ordering_list_due_till_units=ListDueTillUnitsUseCase(
            submissions=ordering_submissions, clock=clock
        ),
        ordering_send_due_orders=SendDueOrdersUseCase(
            submissions=ordering_submissions,
            orders=ordering_orders,
            tables=ordering_tables,
            product_codes=ordering_product_codes,
            till=ordering_till,
            clock=clock,
            guard=ordering_access_guard,
        ),
        billing_get_subscription=GetSubscriptionUseCase(
            subscriptions=billing_subscriptions,
            restaurants=billing_restaurants,
            plan=billing_plan,
            clock=clock,
            guard=billing_access_guard,
        ),
        billing_list_subscriptions=ListSubscriptionsUseCase(
            subscriptions=billing_subscriptions,
            restaurants=billing_restaurants,
            plan=billing_plan,
            clock=clock,
            guard=billing_access_guard,
        ),
        billing_record_payment=RecordPaymentUseCase(
            subscriptions=billing_subscriptions,
            restaurants=billing_restaurants,
            plan=billing_plan,
            clock=clock,
            guard=billing_access_guard,
        ),
        billing_access_guard=billing_access_guard,
        billing_write_gate=billing_write_gate,
        timeclock_get_attendance=timeclock_get_attendance,
        timeclock_get_tolerances=GetTolerancesUseCase(
            config=timeclock_config, guard=timeclock_access_guard
        ),
        timeclock_link_clock_person=LinkClockPersonUseCase(
            source=timeclock_source,
            catalog=timeclock_catalog,
            records=timeclock_records,
            links=timeclock_links,
            staff=timeclock_staff,
            timezones=timeclock_timezones,
            guard=timeclock_access_guard,
        ),
        timeclock_list_clock_people=ListClockPeopleUseCase(
            source=timeclock_source,
            catalog=timeclock_catalog,
            records=timeclock_records,
            links=timeclock_links,
            timezones=timeclock_timezones,
            guard=timeclock_access_guard,
        ),
        timeclock_sync_time_records=SyncTimeRecordsUseCase(
            source=timeclock_source,
            catalog=timeclock_catalog,
            records=timeclock_records,
            timezones=timeclock_timezones,
            clock=clock,
            guard=timeclock_access_guard,
        ),
        timeclock_unlink_clock_person=UnlinkClockPersonUseCase(
            links=timeclock_links, guard=timeclock_access_guard
        ),
        timeclock_update_tolerances=UpdateTolerancesUseCase(
            config=timeclock_config, guard=timeclock_access_guard
        ),
        timeclock_access_guard=timeclock_access_guard,
        delivery_create_courier=CreateCourierUseCase(
            couriers=delivery_couriers,
            ids=id_generator,
            guard=delivery_access_guard,
        ),
        delivery_update_courier=UpdateCourierUseCase(
            couriers=delivery_couriers,
            guard=delivery_access_guard,
        ),
        delivery_list_couriers=ListCouriersUseCase(
            couriers=delivery_couriers,
            guard=delivery_access_guard,
        ),
        delivery_create_delivery=CreateDeliveryUseCase(
            deliveries=delivery_deliveries,
            ids=id_generator,
            clock=clock,
            guard=delivery_access_guard,
        ),
        delivery_update_delivery=UpdateDeliveryUseCase(
            deliveries=delivery_deliveries,
            guard=delivery_access_guard,
        ),
        delivery_dispatch_delivery=DispatchDeliveryUseCase(
            deliveries=delivery_deliveries,
            couriers=delivery_couriers,
            runs=delivery_runs,
            ids=id_generator,
            clock=clock,
            guard=delivery_access_guard,
        ),
        delivery_complete_delivery=CompleteDeliveryUseCase(
            deliveries=delivery_deliveries,
            runs=delivery_runs,
            clock=clock,
            guard=delivery_access_guard,
        ),
        delivery_fail_delivery=FailDeliveryUseCase(
            deliveries=delivery_deliveries,
            runs=delivery_runs,
            clock=clock,
            guard=delivery_access_guard,
        ),
        delivery_list_deliveries=ListDeliveriesUseCase(
            deliveries=delivery_deliveries,
            timezones=delivery_timezones,
            clock=clock,
            guard=delivery_access_guard,
        ),
        delivery_erase_customer_data=EraseCustomerDataUseCase(
            deliveries=delivery_deliveries,
            clock=clock,
        ),
        delivery_cancel_run=CancelRunUseCase(
            runs=delivery_runs,
            deliveries=delivery_deliveries,
            clock=clock,
            guard=delivery_access_guard,
        ),
        delivery_create_run=CreateRunUseCase(
            runs=delivery_runs,
            deliveries=delivery_deliveries,
            couriers=delivery_couriers,
            ids=id_generator,
            clock=clock,
            guard=delivery_access_guard,
        ),
        delivery_depart_run=DepartRunUseCase(
            runs=delivery_runs,
            deliveries=delivery_deliveries,
            couriers=delivery_couriers,
            clock=clock,
            guard=delivery_access_guard,
        ),
        delivery_get_run=GetRunUseCase(
            runs=delivery_runs,
            deliveries=delivery_deliveries,
            guard=delivery_access_guard,
        ),
        delivery_list_runs=ListRunsUseCase(
            runs=delivery_runs,
            deliveries=delivery_deliveries,
            timezones=delivery_timezones,
            clock=clock,
            guard=delivery_access_guard,
        ),
        delivery_record_stop_outcome=RecordStopOutcomeUseCase(
            runs=delivery_runs,
            deliveries=delivery_deliveries,
            clock=clock,
            guard=delivery_access_guard,
        ),
        delivery_update_run=UpdateRunUseCase(
            runs=delivery_runs,
            deliveries=delivery_deliveries,
            couriers=delivery_couriers,
            guard=delivery_access_guard,
        ),
        delivery_get_courier_link=GetCourierLinkUseCase(
            runs=delivery_runs, links=delivery_links, guard=delivery_access_guard
        ),
        delivery_issue_courier_link=IssueCourierLinkUseCase(
            runs=delivery_runs,
            links=delivery_links,
            issuer=delivery_link_issuer,
            clock=clock,
            guard=delivery_access_guard,
        ),
        delivery_revoke_courier_link=RevokeCourierLinkUseCase(
            runs=delivery_runs, links=delivery_links, guard=delivery_access_guard
        ),
        delivery_get_courier_run=GetCourierRunUseCase(
            access=delivery_courier_access, deliveries=delivery_deliveries
        ),
        delivery_record_courier_outcome=RecordCourierOutcomeUseCase(
            access=delivery_courier_access,
            runs=delivery_runs,
            deliveries=delivery_deliveries,
            clock=clock,
        ),
        delivery_import_pos_orders=ImportPosOrdersUseCase(
            pos=delivery_pos_orders,
            orders=PostgresPosOrderRepository(engine),
            timezones=delivery_timezones,
            ids=id_generator,
            clock=clock,
            guard=delivery_access_guard,
        ),
        delivery_access_guard=delivery_access_guard,
        hub_get_hub_overview=hub_get_hub_overview,
        hub_access_guard=hub_access_guard,
        inventory_link_supplier_item=LinkSupplierItemUseCase(
            links=inventory_links,
            ingredients=inventory_ingredients,
            guard=inventory_access_guard,
        ),
        inventory_list_invoices=ListInvoicesUseCase(
            invoices=inventory_invoices,
            authors=inventory_authors,
            guard=inventory_access_guard,
        ),
        inventory_preview_invoice=PreviewInvoiceUseCase(
            reader=inventory_invoice_reader,
            invoices=inventory_invoices,
            links=inventory_links,
            ingredients=inventory_ingredients,
            guard=inventory_access_guard,
        ),
        inventory_receive_invoice=ReceiveInvoiceUseCase(
            reader=inventory_invoice_reader,
            invoices=inventory_invoices,
            links=inventory_links,
            ingredients=inventory_ingredients,
            ids=id_generator,
            clock=clock,
            guard=inventory_access_guard,
        ),
        inventory_reverse_invoice=ReverseInvoiceUseCase(
            invoices=inventory_invoices,
            clock=clock,
            guard=inventory_access_guard,
        ),
        inventory_set_not_stock=SetNotStockUseCase(
            links=inventory_links,
            guard=inventory_access_guard,
        ),
        billing_request_signup=RequestSignupUseCase(
            signups=billing_signups,
            accounts=billing_owner_accounts,
            link_issuer=billing_signup_links,
            email_sender=sender,
            id_generator=id_generator,
            clock=clock,
            limits=SignupLimits(
                per_origin=cfg.signup_max_per_origin,
                per_email=cfg.signup_max_per_email,
                window=SIGNUP_WINDOW,
            ),
            link_ttl=invitation_ttl,
            terms_version=cfg.signup_terms_version,
            base_url=cfg.app_base_url,
        ),
        billing_confirm_signup=ConfirmSignupUseCase(
            signups=billing_signups,
            accounts=billing_owner_accounts,
            link_issuer=billing_signup_links,
            plan=billing_plan,
            clock=clock,
        ),
        signup_enabled=cfg.signup_enabled,
        billing_get_signup_availability=GetSignupAvailabilityUseCase(
            enabled=cfg.signup_enabled, terms_version=cfg.signup_terms_version
        ),
        billing_issue_charge=IssueChargeUseCase(
            subscriptions=billing_subscriptions,
            restaurants=billing_restaurants,
            plan=billing_plan,
            clock=clock,
            guard=billing_access_guard,
            charges=billing_charges,
            id_generator=id_generator,
            provider=billing_provider,
        ),
        billing_handle_payment_notice=(
            HandlePaymentNoticeUseCase(
                charges=billing_charges, provider=billing_provider, plan=billing_plan, clock=clock
            )
            if billing_provider is not None
            else None
        ),
        billing_notice_authenticator=(
            NoticeAuthenticator(cfg.asaas_webhook_token.get_secret_value())
            if cfg.asaas_webhook_token is not None
            else None
        ),
        inventory_deplete_sales_day=DepleteSalesDayUseCase(
            sales=inventory_sales,
            products=inventory_products,
            recipes=inventory_recipes,
            ingredients=inventory_ingredients,
            timezones=inventory_timezones,
            depletions=inventory_depletions,
            clock=clock,
            guard=inventory_access_guard,
        ),
        inventory_get_sales_depletion=GetSalesDepletionUseCase(
            sales=inventory_sales,
            products=inventory_products,
            recipes=inventory_recipes,
            ingredients=inventory_ingredients,
            timezones=inventory_timezones,
            depletions=inventory_depletions,
            authors=inventory_authors,
            clock=clock,
            guard=inventory_access_guard,
        ),
        inventory_clear_reorder_point=ClearReorderPointUseCase(
            points=inventory_points,
            ingredients=inventory_ingredients,
            guard=inventory_access_guard,
        ),
        inventory_get_stock_alert=GetStockAlertUseCase(
            alerts=inventory_alerts,
            guard=inventory_access_guard,
        ),
        inventory_list_reorder_points=ListReorderPointsUseCase(
            points=inventory_points,
            ingredients=inventory_ingredients,
            entries=inventory_entries,
            guard=inventory_access_guard,
        ),
        inventory_set_reorder_point=SetReorderPointUseCase(
            points=inventory_points,
            ingredients=inventory_ingredients,
            entries=inventory_entries,
            guard=inventory_access_guard,
        ),
        inventory_set_stock_alert=SetStockAlertUseCase(
            alerts=inventory_alerts,
            guard=inventory_access_guard,
        ),
        database_health_check=DatabaseHealthCheck(cfg.database_url),
    )


def wire_command_dependencies(settings: Settings) -> CommandDependencies:
    """Monta os comandos sem usuário sobre o mesmo grafo da API.

    É o único lugar que recebe a `IdentitySystemActorFacade` (ADR 0.0.0037 §6): cada trabalho
    leva só a emissão da sua finalidade.
    """
    engine = build_engine(settings.database_url)
    deps = wire_dependencies(settings, email_sender=RefusingSender(), engine=engine)
    system_actors = IdentitySystemActorFacade(
        IssueSystemActorUseCase(PostgresRestaurantRepository(engine))
    )
    return CommandDependencies(
        sales_sync=SalesSyncJob(
            list_units=deps.pos_list_linked_units,
            sync_sales=deps.pos_sync_recent_sales,
            issue_actor=lambda tenant_id: system_actors.issue("sales_sync", tenant_id=tenant_id),
        ),
        time_record_sync=TimeRecordSyncJob(
            clocks=tuple(
                ClockAddress(source.tenant_id, source.unit_id, source.source_id)
                for source in settings.timeclock_sources
            ),
            sync_time_records=deps.timeclock_sync_time_records,
            issue_actor=lambda tenant_id: system_actors.issue(
                "timeclock_sync", tenant_id=tenant_id
            ),
        ),
        table_order_sending=SendTableOrdersJob(
            list_units=deps.ordering_list_due_till_units,
            send_orders=deps.ordering_send_due_orders,
            issue_actor=lambda tenant_id: system_actors.issue(
                "table_order_sending", tenant_id=tenant_id
            ),
        ),
    )


def build_http_wiring(deps: ApplicationDependencies) -> HttpWiring:
    """Carrega os adapters HTTP dos bounded contexts e monta o que `create_app()` registra.

    **É aqui que as 17 rotas de staff passam a existir na aplicação.** Até esta
    Stage o BC era surdo-mudo: os use cases e o `staff_access_guard` estavam
    montados e nada no boot os alcançava. Os seis módulos de borda entram por
    import **estático** desde a #45; até então vinham por `importlib`, porque o
    pacote se chamava `in`.

    `create_engine` não abre conexão, então registrar um segundo router não muda
    o comportamento de boot: montar o grafo continua não exigindo banco no ar.
    """
    overrides: dict[Callable[..., Any], Callable[..., Any]] = {
        router_module._get_authenticate_user: lambda: deps.identity_authenticate_user,
        router_module._get_refresh_session: lambda: deps.identity_refresh_session,
        router_module._get_revoke_session: lambda: deps.identity_revoke_session,
        router_module._get_provision_restaurant: lambda: deps.identity_provision_restaurant,
        router_module._get_create_unit: lambda: deps.identity_create_unit,
        router_module._get_update_unit: lambda: deps.identity_update_unit,
        router_module._get_create_user: lambda: deps.identity_create_user,
        router_module._get_list_users: lambda: deps.identity_list_users,
        router_module._get_update_user_access: lambda: deps.identity_update_user_access,
        router_module._get_change_account_status: lambda: deps.identity_change_account_status,
        router_module._get_get_my_account: lambda: deps.identity_get_my_account,
        router_module._get_change_my_name: lambda: deps.identity_change_my_name,
        router_module._get_start_impersonation: lambda: deps.identity_start_impersonation,
        router_module._get_list_platform_restaurants: (
            lambda: deps.identity_list_platform_restaurants
        ),
        router_module._get_invite_user: lambda: deps.identity_invite_user,
        router_module._get_invite_owner: lambda: deps.identity_invite_owner,
        router_module._get_correct_owner_email: lambda: deps.identity_correct_owner_email,
        router_module._get_reissue_setup_link: lambda: deps.identity_reissue_setup_link,
        router_module._get_request_password_reset: (lambda: deps.identity_request_password_reset),
        router_module._get_set_password_with_token: (lambda: deps.identity_set_password_with_token),
        router_module._get_guard: lambda: deps.identity_guard,
        router_module._get_get_module_settings: lambda: deps.identity_get_module_settings,
        router_module._get_update_module_settings: lambda: deps.identity_update_module_settings,
    }

    # As 17 entradas de staff: os 16 use cases mais o guard. Escritas uma a uma,
    # como as de identity, e não derivadas por convenção de nome: o wiring é o
    # lugar onde a ligação entre duas peças é **declarada**, e uma convenção aqui
    # trocaria um erro em tempo de boot por um `getattr` que acerta por acidente.
    # A completude é cobrada por teste que enumera os `_get_*` do router.
    overrides.update(
        {
            staff_dependencies_module.get_access_guard: lambda: deps.staff_access_guard,
            staff_router_module._get_create_job_function: (lambda: deps.staff_create_job_function),
            staff_router_module._get_link_existing_login: lambda: deps.staff_link_existing_login,
            staff_router_module._get_relink_login: lambda: deps.staff_relink_login,
            staff_router_module._get_unlink_login: lambda: deps.staff_unlink_login,
            staff_router_module._get_list_job_functions: lambda: deps.staff_list_job_functions,
            staff_router_module._get_set_job_function_units: (
                lambda: deps.staff_set_job_function_units
            ),
            staff_router_module._get_rename_job_function: (lambda: deps.staff_rename_job_function),
            staff_router_module._get_delete_job_function: (lambda: deps.staff_delete_job_function),
            staff_router_module._get_create_employee: lambda: deps.staff_create_employee,
            staff_router_module._get_list_employees: lambda: deps.staff_list_employees,
            staff_router_module._get_rename_employee: lambda: deps.staff_rename_employee,
            staff_router_module._get_delete_employee: lambda: deps.staff_delete_employee,
            staff_router_module._get_assign_job_functions: (
                lambda: deps.staff_assign_job_functions
            ),
            staff_router_module._get_change_workload_profile: (
                lambda: deps.staff_change_workload_profile
            ),
            staff_router_module._get_declare_shift_preference: (
                lambda: deps.staff_declare_shift_preference
            ),
            staff_router_module._get_register_unavailability: (
                lambda: deps.staff_register_unavailability
            ),
            staff_router_module._get_remove_unavailability: (
                lambda: deps.staff_remove_unavailability
            ),
            staff_router_module._get_deactivate_employee: (lambda: deps.staff_deactivate_employee),
            staff_router_module._get_reactivate_employee: (lambda: deps.staff_reactivate_employee),
            staff_router_module._get_create_login_for_employee: (
                lambda: deps.staff_create_login_for_employee
            ),
            staff_router_module._get_copy_employee_to_unit: (
                lambda: deps.staff_copy_employee_to_unit
            ),
        }
    )

    # As onze entradas de scheduling: o guard e os sete use cases da Stage 4.5, os dois da
    # configuração do restaurante (Stage 4.8) e a prévia do auto-preenchimento (Stage 5.2).
    overrides.update(
        {
            scheduling_dependencies_module.get_access_guard: (lambda: deps.scheduling_access_guard),
            scheduling_router_module._get_create_schedule: (
                lambda: deps.scheduling_create_schedule
            ),
            scheduling_router_module._get_get_schedule: lambda: deps.scheduling_get_schedule,
            scheduling_router_module._get_evaluate_schedule: (
                lambda: deps.scheduling_evaluate_schedule
            ),
            scheduling_router_module._get_publish_schedule: (
                lambda: deps.scheduling_publish_schedule
            ),
            scheduling_router_module._get_calendar: lambda: deps.scheduling_get_calendar,
            scheduling_router_module._get_list_past_schedules: (
                lambda: deps.scheduling_list_past_schedules
            ),
            scheduling_router_module._get_my_schedule: lambda: deps.scheduling_get_my_schedule,
            scheduling_router_module._get_get_scheduling_settings: (
                lambda: deps.scheduling_get_scheduling_settings
            ),
            scheduling_router_module._get_update_scheduling_settings: (
                lambda: deps.scheduling_update_scheduling_settings
            ),
            scheduling_router_module._get_preview_autofill: (
                lambda: deps.scheduling_preview_autofill
            ),
        }
    )

    # Catalog (Stages 9.1 e 11.3): o guard e os use cases, um a um.
    overrides.update(
        {
            catalog_dependencies_module.get_access_guard: lambda: deps.catalog_access_guard,
            catalog_router_module._get_create_product: lambda: deps.catalog_create_product,
            catalog_router_module._get_list_products: lambda: deps.catalog_list_products,
            catalog_router_module._get_update_product: lambda: deps.catalog_update_product,
            catalog_router_module._get_edit_menu_item: lambda: deps.catalog_edit_menu_item,
            catalog_router_module._get_get_unit_menu: lambda: deps.catalog_get_unit_menu,
            catalog_router_module._get_list_menu_items: lambda: deps.catalog_list_menu_items,
            catalog_router_module._get_set_sold_out: lambda: deps.catalog_set_sold_out,
            catalog_router_module._get_import_pos_products: (
                lambda: deps.catalog_import_pos_products
            ),
            catalog_router_module._get_preview_pos_import: (
                lambda: deps.catalog_preview_pos_import
            ),
        }
    )

    # Inventory (Stage 9.2): o guard e os use cases, um a um.
    overrides.update(
        {
            inventory_dependencies_module.get_access_guard: lambda: deps.inventory_access_guard,
            inventory_router_module._get_create_ingredient: lambda: (
                deps.inventory_create_ingredient
            ),
            inventory_router_module._get_delete_ingredient: lambda: (
                deps.inventory_delete_ingredient
            ),
            inventory_router_module._get_list_stock: lambda: deps.inventory_list_stock,
            inventory_router_module._get_list_stock_entries: lambda: (
                deps.inventory_list_stock_entries
            ),
            inventory_router_module._get_record_count: lambda: deps.inventory_record_count,
            inventory_router_module._get_record_loss: lambda: deps.inventory_record_loss,
            inventory_router_module._get_record_receipt: lambda: deps.inventory_record_receipt,
            inventory_router_module._get_rename_ingredient: lambda: (
                deps.inventory_rename_ingredient
            ),
            inventory_router_module._get_reverse_entry: lambda: deps.inventory_reverse_entry,
        }
    )
    # Inventory, ficha técnica (Stage 9.5).
    overrides.update(
        {
            inventory_router_module._get_get_recipe: lambda: deps.inventory_get_recipe,
            inventory_router_module._get_list_products_without_recipe: lambda: (
                deps.inventory_list_products_without_recipe
            ),
            inventory_router_module._get_save_recipe: lambda: deps.inventory_save_recipe,
        }
    )

    # Pos (Stage 10.1): o guard e os três use cases.
    overrides.update(
        {
            pos_dependencies_module.get_access_guard: lambda: deps.pos_access_guard,
            pos_router_module._get_import_sales_file: lambda: deps.pos_import_sales_file,
            pos_router_module._get_read_sales_day: lambda: deps.pos_read_sales_day,
            pos_router_module._get_read_sales_month: lambda: deps.pos_read_sales_month,
            pos_router_module._get_delete_pos_credentials: lambda: deps.pos_delete_pos_credentials,
            pos_router_module._get_link_unit_shop: lambda: deps.pos_link_unit_shop,
            pos_router_module._get_list_pos_shops: lambda: deps.pos_list_pos_shops,
            pos_router_module._get_read_pos_connection: lambda: deps.pos_read_pos_connection,
            pos_router_module._get_save_pos_credentials: lambda: deps.pos_save_pos_credentials,
            pos_router_module._get_sync_sales: lambda: deps.pos_sync_sales,
            pos_router_module._get_unlink_unit_shop: lambda: deps.pos_unlink_unit_shop,
        }
    )

    # Ordering (Stage 11.2): o guard e os use cases, um a um.
    overrides.update(
        {
            ordering_dependencies_module.get_access_guard: lambda: deps.ordering_access_guard,
            ordering_router_module._get_change_order_status: lambda: (
                deps.ordering_change_order_status
            ),
            ordering_router_module._get_close_table_service: lambda: (
                deps.ordering_close_table_service
            ),
            ordering_router_module._get_create_table: lambda: deps.ordering_create_table,
            ordering_router_module._get_get_table_service: lambda: deps.ordering_get_table_service,
            ordering_router_module._get_list_kitchen_queue: lambda: (
                deps.ordering_list_kitchen_queue
            ),
            ordering_router_module._get_list_tables: lambda: deps.ordering_list_tables,
            ordering_router_module._get_open_table_service: lambda: (
                deps.ordering_open_table_service
            ),
            ordering_router_module._get_place_order: lambda: deps.ordering_place_order,
            ordering_router_module._get_rotate_table_code: lambda: deps.ordering_rotate_table_code,
            ordering_router_module._get_update_table: lambda: deps.ordering_update_table,
        }
    )
    # As rotas sem login (Stage 11.4).
    overrides.update(
        {
            ordering_public_router_module._get_get_customer_menu: lambda: (
                deps.ordering_get_customer_menu
            ),
            ordering_public_router_module._get_get_customer_orders: lambda: (
                deps.ordering_get_customer_orders
            ),
            ordering_public_router_module._get_place_customer_order: lambda: (
                deps.ordering_place_customer_order
            ),
        }
    )
    # A lista do caixa (Stage 11.5).
    overrides.update(
        {
            ordering_till_router_module._get_get_till_sending: lambda: (
                deps.ordering_get_till_sending
            ),
            ordering_till_router_module._get_hold_till_order: lambda: deps.ordering_hold_till_order,
            ordering_till_router_module._get_list_till_orders: lambda: (
                deps.ordering_list_till_orders
            ),
            ordering_till_router_module._get_resend_till_order: lambda: (
                deps.ordering_resend_till_order
            ),
            ordering_till_router_module._get_settle_till_order: lambda: (
                deps.ordering_settle_till_order
            ),
        }
    )

    # Billing (Stage 13.2): o guard e os três use cases.
    overrides.update(
        {
            billing_dependencies_module.get_access_guard: lambda: deps.billing_access_guard,
            billing_router_module._get_get_subscription: lambda: deps.billing_get_subscription,
            billing_router_module._get_list_subscriptions: lambda: deps.billing_list_subscriptions,
            billing_router_module._get_record_payment: lambda: deps.billing_record_payment,
        }
    )

    # Delivery (Stage 12.2): o guard e os use cases, um a um.
    overrides.update(
        {
            delivery_dependencies_module.get_access_guard: lambda: deps.delivery_access_guard,
            delivery_router_module._get_create_courier: lambda: deps.delivery_create_courier,
            delivery_router_module._get_update_courier: lambda: deps.delivery_update_courier,
            delivery_router_module._get_list_couriers: lambda: deps.delivery_list_couriers,
            delivery_router_module._get_create_delivery: lambda: deps.delivery_create_delivery,
            delivery_router_module._get_update_delivery: lambda: deps.delivery_update_delivery,
            delivery_router_module._get_dispatch_delivery: lambda: deps.delivery_dispatch_delivery,
            delivery_router_module._get_complete_delivery: lambda: deps.delivery_complete_delivery,
            delivery_router_module._get_fail_delivery: lambda: deps.delivery_fail_delivery,
            delivery_router_module._get_list_deliveries: lambda: deps.delivery_list_deliveries,
            delivery_router_module._get_cancel_run: lambda: deps.delivery_cancel_run,
            delivery_router_module._get_create_run: lambda: deps.delivery_create_run,
            delivery_router_module._get_depart_run: lambda: deps.delivery_depart_run,
            delivery_router_module._get_get_run: lambda: deps.delivery_get_run,
            delivery_router_module._get_list_runs: lambda: deps.delivery_list_runs,
            delivery_router_module._get_record_stop_outcome: lambda: (
                deps.delivery_record_stop_outcome
            ),
            delivery_router_module._get_update_run: lambda: deps.delivery_update_run,
            # Stage 12.5
            delivery_pos_import_router_module._get_import_pos_orders: (
                lambda: deps.delivery_import_pos_orders
            ),
        }
    )
    # O link do entregador (Stage 12.4).
    overrides.update(
        {
            delivery_router_module._get_get_courier_link: lambda: deps.delivery_get_courier_link,
            delivery_router_module._get_issue_courier_link: lambda: (
                deps.delivery_issue_courier_link
            ),
            delivery_router_module._get_revoke_courier_link: lambda: (
                deps.delivery_revoke_courier_link
            ),
            delivery_courier_router_module._get_get_courier_run: lambda: (
                deps.delivery_get_courier_run
            ),
            delivery_courier_router_module._get_record_courier_outcome: lambda: (
                deps.delivery_record_courier_outcome
            ),
        }
    )

    # Inventory, nota de compra (Stage 9.4).
    overrides.update(
        {
            inventory_invoices_router_module._get_link_supplier_item: lambda: (
                deps.inventory_link_supplier_item
            ),
            inventory_invoices_router_module._get_list_invoices: lambda: (
                deps.inventory_list_invoices
            ),
            inventory_invoices_router_module._get_preview_invoice: lambda: (
                deps.inventory_preview_invoice
            ),
            inventory_invoices_router_module._get_receive_invoice: lambda: (
                deps.inventory_receive_invoice
            ),
            inventory_invoices_router_module._get_reverse_invoice: lambda: (
                deps.inventory_reverse_invoice
            ),
            inventory_invoices_router_module._get_set_not_stock: lambda: (
                deps.inventory_set_not_stock
            ),
        }
    )

    overrides[billing_signup_availability_router_module._get_get_signup_availability] = lambda: (
        deps.billing_get_signup_availability
    )

    # Cadastro público (Stage 13.5): desligado, o router não é montado e a rota não existe.
    optional_routers: tuple[APIRouter, ...] = ()
    if deps.signup_enabled:
        optional_routers = (billing_signup_router_module.router,)
        overrides.update(
            {
                billing_signup_router_module._get_request_signup: (
                    lambda: deps.billing_request_signup
                ),
                billing_signup_router_module._get_confirm_signup: (
                    lambda: deps.billing_confirm_signup
                ),
            }
        )

    # Billing (Stage 13.3): a rota do dono existe sempre; a do aviso, só com a credencial.
    overrides[billing_payment_router_module._get_issue_charge] = lambda: deps.billing_issue_charge
    billing_notice_routers: tuple[APIRouter, ...] = ()
    if deps.billing_handle_payment_notice is not None:
        overrides.update(
            {
                billing_payment_router_module._get_handle_payment_notice: (
                    lambda: deps.billing_handle_payment_notice
                ),
                billing_payment_router_module.get_notice_authenticator: (
                    lambda: deps.billing_notice_authenticator
                ),
            }
        )
        billing_notice_routers = (billing_payment_router_module.notice_router,)

    # Timeclock (Stage 7.5): o guard e os use cases, um a um.
    overrides.update(
        {
            timeclock_dependencies_module.get_access_guard: lambda: deps.timeclock_access_guard,
            timeclock_router_module._get_get_attendance: lambda: deps.timeclock_get_attendance,
            timeclock_router_module._get_get_tolerances: lambda: deps.timeclock_get_tolerances,
            timeclock_router_module._get_link_clock_person: lambda: (
                deps.timeclock_link_clock_person
            ),
            timeclock_router_module._get_list_clock_people: lambda: (
                deps.timeclock_list_clock_people
            ),
            timeclock_router_module._get_sync_time_records: lambda: (
                deps.timeclock_sync_time_records
            ),
            timeclock_router_module._get_unlink_clock_person: lambda: (
                deps.timeclock_unlink_clock_person
            ),
            timeclock_router_module._get_update_tolerances: lambda: (
                deps.timeclock_update_tolerances
            ),
        }
    )

    # Inventory, baixa pela venda do dia (Stage 9.6).
    overrides.update(
        {
            inventory_sales_depletions_router_module._get_deplete_sales_day: lambda: (
                deps.inventory_deplete_sales_day
            ),
            inventory_sales_depletions_router_module._get_get_sales_depletion: lambda: (
                deps.inventory_get_sales_depletion
            ),
        }
    )

    # Inventory, ponto de reposição e aviso (Stage 9.7).
    overrides.update(
        {
            inventory_replenishment_router_module._get_clear_reorder_point: lambda: (
                deps.inventory_clear_reorder_point
            ),
            inventory_replenishment_router_module._get_get_stock_alert: lambda: (
                deps.inventory_get_stock_alert
            ),
            inventory_replenishment_router_module._get_list_reorder_points: lambda: (
                deps.inventory_list_reorder_points
            ),
            inventory_replenishment_router_module._get_set_reorder_point: lambda: (
                deps.inventory_set_reorder_point
            ),
            inventory_replenishment_router_module._get_set_stock_alert: lambda: (
                deps.inventory_set_stock_alert
            ),
        }
    )

    # Hub (Stage 8.2): o guard e o use case.
    overrides.update(
        {
            hub_dependencies_module.get_access_guard: lambda: deps.hub_access_guard,
            hub_router_module._get_get_hub_overview: lambda: deps.hub_get_hub_overview,
        }
    )

    return HttpWiring(
        routers=(
            router_module.router,
            staff_router_module.router,
            scheduling_router_module.router,
            catalog_router_module.router,
            inventory_router_module.router,
            pos_router_module.router,
            ordering_router_module.router,
            # Sem login (Stage 11.4, ADR 11.4.0001).
            ordering_public_router_module.router,
            ordering_till_router_module.router,
            billing_router_module.router,
            delivery_router_module.router,
            # Sem login (Stage 12.4, ADR 12.4.0001).
            delivery_courier_router_module.router,
            inventory_invoices_router_module.router,
            billing_signup_availability_router_module.router,
            *optional_routers,
            billing_payment_router_module.router,
            *billing_notice_routers,
            timeclock_router_module.router,
            inventory_sales_depletions_router_module.router,
            inventory_replenishment_router_module.router,
            hub_router_module.router,
            delivery_pos_import_router_module.router,
        ),
        register_error_handlers=(
            error_handlers_module.register_identity_error_handlers,
            staff_error_handlers_module.register_staff_error_handlers,
            scheduling_error_handlers_module.register_scheduling_error_handlers,
            catalog_error_handlers_module.register_catalog_error_handlers,
            inventory_error_handlers_module.register_inventory_error_handlers,
            pos_error_handlers_module.register_pos_error_handlers,
            ordering_error_handlers_module.register_ordering_error_handlers,
            billing_error_handlers_module.register_billing_error_handlers,
            delivery_error_handlers_module.register_delivery_error_handlers,
            timeclock_error_handlers_module.register_timeclock_error_handlers,
            hub_error_handlers_module.register_hub_error_handlers,
        ),
        dependency_overrides=overrides,
        write_gate=deps.billing_write_gate,
    )
