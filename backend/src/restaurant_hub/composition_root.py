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

from fastapi import APIRouter, FastAPI
from sqlalchemy import Engine

from restaurant_hub.composition.catalog import CatalogDependencies, wire_catalog, wire_catalog_http
from restaurant_hub.composition.common import wire_common
from restaurant_hub.composition.identity import (
    IdentityDependencies,
    wire_identity,
    wire_identity_command,
    wire_identity_http,
)
from restaurant_hub.composition.inventory import (
    InventoryDependencies,
    wire_inventory,
    wire_inventory_http,
)
from restaurant_hub.composition.pos import (
    PosDependencies,
    SalesSyncJob,
    wire_pos,
    wire_pos_command,
    wire_pos_http,
)
from restaurant_hub.composition.scheduling import (
    SchedulingDependencies,
    wire_scheduling,
    wire_scheduling_http,
)
from restaurant_hub.composition.staff import StaffDependencies, wire_staff, wire_staff_http

# --- billing (Stage 13.2) — adapters, o guard e os três use cases, num bloco próprio
from restaurant_hub.features.billing.adapters.inbound.http import (
    dependencies as billing_dependencies_module,
)
from restaurant_hub.features.billing.adapters.inbound.http import (
    error_handlers as billing_error_handlers_module,
)

# --- billing (Stage 13.3) — a cobrança pelo provedor de pagamento, num bloco próprio
from restaurant_hub.features.billing.adapters.inbound.http import (
    payment_router as billing_payment_router_module,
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
from restaurant_hub.features.billing.adapters.inbound.http.payment_notice import (
    NoticeAuthenticator,
)
from restaurant_hub.features.billing.adapters.out.asaas.asaas_client import AsaasClient
from restaurant_hub.features.billing.adapters.out.asaas.asaas_payment_provider import (
    AsaasPaymentProvider,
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
from restaurant_hub.features.billing.adapters.out.postgres.charge_repository import (
    PostgresChargeRepository,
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
from restaurant_hub.features.billing.application.use_cases.handle_payment_notice import (
    HandlePaymentNoticeUseCase,
)
from restaurant_hub.features.billing.application.use_cases.issue_charge import (
    IssueChargeUseCase,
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

# --- catalog (Stage 9.1) — adapters, o guard e os três use cases, num bloco próprio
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

# --- inventory (Stages 9.2 e 9.4) — adapters, o guard e os use cases, num bloco próprio
# --- inventory, ponto de reposição e aviso (Stage 9.7)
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
# --- scheduling (Stages 4.4 e 4.5) — adapters, o guard e os sete use cases, num bloco próprio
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
from restaurant_hub.shared.infrastructure.config.settings import Settings, get_settings
from restaurant_hub.shared.infrastructure.database.connection import build_engine
from restaurant_hub.shared.infrastructure.database.health_check import DatabaseHealthCheck
from restaurant_hub.shared.infrastructure.email.refusing_sender import RefusingSender
from restaurant_hub.shared.infrastructure.http.write_gate import WriteGate
from restaurant_hub.shared.infrastructure.limits.in_memory_request_limiter import (
    InMemoryRequestLimiter,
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

    identity: IdentityDependencies
    staff: StaffDependencies
    scheduling: SchedulingDependencies
    pos: PosDependencies
    catalog: CatalogDependencies
    inventory: InventoryDependencies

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

    # Stage 13.3 — a cobrança pelo provedor. As duas de baixo são `None` sem credencial, e a
    # rota do aviso então não existe.
    billing_issue_charge: IssueChargeUseCase
    billing_handle_payment_notice: HandlePaymentNoticeUseCase | None
    billing_notice_authenticator: NoticeAuthenticator | None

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
    common = wire_common(cfg, email_sender=email_sender, engine=engine)
    identity = wire_identity(common)
    shared = identity.facades
    staff = wire_staff(common, shared)
    scheduling = wire_scheduling(common, shared, staff=staff.read)
    pos = wire_pos(common, shared)
    catalog = wire_catalog(common, shared, pos_catalog=pos.products)
    inventory = wire_inventory(common, shared, catalog=catalog.read, pos_sales=pos.sales)

    ordering_authors = OrderingLocalAuthorNames(shared.account_names)

    # Ordering (Stage 11.2): os três repositórios sobre o **mesmo** `Engine`, e o `AccessGuard`
    # sobre a mesma decisão de acesso dos outros BCs.
    ordering_tables = PostgresDiningTableRepository(common.engine)
    ordering_services = PostgresTableServiceRepository(common.engine)
    ordering_orders = PostgresOrderRepository(common.engine)
    ordering_codes = RandomTableCodeGenerator()
    ordering_access_guard = OrderingLocalAccessGuard(
        access=shared.access,
        authenticate_request=shared.authenticate_request,
    )

    # O cliente na mesa (Stage 11.4): o cardápio da fachada de catalog, sobre os **mesmos**
    # repositórios das rotas dele, e a entrada pelo código da mesa. O limitador é um só para as
    # três rotas: é ele que guarda a contagem.
    ordering_menu = LocalMenu(catalog.read)
    # O caixa (Stage 11.5): o código do produto em catalog e o envio pela fachada de pos, com as
    # mesmas chaves e ligações das rotas dele.
    ordering_submissions = PostgresTillSubmissionRepository(common.engine)
    ordering_product_codes = LocalProductCodes(catalog.read)
    ordering_till = LocalTill(pos.orders)

    # Billing (Stage 13.2): o repositório sobre o **mesmo** `Engine`, o `AccessGuard` sobre a
    # mesma decisão de acesso, e os restaurantes pela fachada de identity, sobre os **mesmos**
    # repositórios das rotas dela. O plano é a configuração, conferida pelo domínio no boot.
    billing_subscriptions = PostgresSubscriptionRepository(common.engine)
    billing_restaurants = LocalRestaurantDirectory(shared.restaurants)
    billing_plan = Plan(
        unit_price=Money(cfg.billing_unit_price) if cfg.billing_unit_price is not None else None,
        trial_days=cfg.billing_trial_days,
        overdue_grace_days=cfg.billing_overdue_grace_days,
        blocks_writes=cfg.billing_blocks_writes,
    )
    billing_access_guard = BillingLocalAccessGuard(
        access=shared.access,
        authenticate_request=shared.authenticate_request,
    )
    # Stage 13.3: sem a credencial do Asaas não há provedor. Só uma das duas variáveis é recusada
    # no boot, em `deployment_guard.py`.
    billing_charges = PostgresChargeRepository(common.engine)
    billing_provider = (
        AsaasPaymentProvider(AsaasClient(cfg.asaas_api_key.get_secret_value()))
        if cfg.asaas_api_key is not None
        else None
    )

    # Stage 13.4: o restaurante é o do token, lido pelo **mesmo** guard das rotas, e quem responde
    # se ele grava é billing. Desligado, não existe porta: nem a leitura da assinatura acontece.
    billing_write_access = BillingWriteAccessFacade(
        BillingReadFacade(billing_subscriptions, billing_plan, common.clock)
    )
    # A mesma resposta para o pedido do cliente na mesa, que chega sem token (Stage 11.4).
    ordering_table_access = TableAccess(
        tables=ordering_tables,
        modules=LocalModuleSwitch(shared.modules),
        permit=LocalWritePermit(billing_write_access),
        limiter=InMemoryRequestLimiter(),
        limits=PublicLimits(
            per_origin=cfg.table_ordering_origin_limit,
            refused_per_origin=cfg.table_ordering_refused_limit,
            per_table=cfg.table_ordering_table_limit,
            orders_per_table=cfg.table_ordering_order_limit,
        ),
    )

    billing_write_gate = (
        WriteGate(
            tenant_of=lambda request: shared.authenticate_request(request).tenant_id,
            accepts_writes=billing_write_access.accepts_writes,
            confirm_account=shared.confirm_account,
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
    timeclock_records = PostgresTimeRecordRepository(common.engine)
    timeclock_links = PostgresClockPersonLinkRepository(common.engine)
    timeclock_config = PostgresToleranceConfigRepository(common.engine)
    timeclock_timezones = LocalUnitTimezone(shared.units)
    timeclock_staff = TimeclockLocalStaffReadAdapter(staff.read)
    timeclock_schedule = LocalScheduleReadAdapter(scheduling.read)
    timeclock_access_guard = TimeclockLocalAccessGuard(
        access=shared.access,
        authenticate_request=shared.authenticate_request,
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
    hub_access_guard = HubLocalAccessGuard(
        access=shared.access,
        authenticate_request=shared.authenticate_request,
    )
    hub_get_hub_overview = GetHubOverviewUseCase(
        schedule=HubLocalScheduleReadAdapter(scheduling.read),
        staff=HubLocalStaffReadAdapter(staff.read),
        attendance=LocalAttendanceReadAdapter(AttendanceReadFacade(timeclock_get_attendance)),
        units=LocalUnitDirectory(shared.visible_units),
        guard=hub_access_guard,
    )

    # Delivery (Stage 12.2): os dois repositórios sobre o **mesmo** `Engine`, o `AccessGuard` como
    # o dos outros BCs, e o fuso da unidade lido de identity, sobre o mesmo repositório de unidades.
    delivery_couriers = PostgresCourierRepository(common.engine)
    delivery_deliveries = PostgresDeliveryRepository(common.engine)
    delivery_runs = PostgresDeliveryRunRepository(common.engine)
    delivery_access_guard = DeliveryLocalAccessGuard(
        access=shared.access,
        authenticate_request=shared.authenticate_request,
    )
    delivery_timezones = LocalUnitTimezoneReader(shared.units)
    # O link do entregador (Stage 12.4), com contagem própria: a de ordering tem as chaves dela.
    delivery_links = PostgresCourierLinkRepository(common.engine)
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
    delivery_pos_orders = LocalPosOrderReader(pos.delivery_orders)

    # Cadastro público (Stage 13.5): os cadastros sobre o **mesmo** `Engine`, e a conta do dono pela
    # fachada de identity, sobre os **mesmos** repositórios e a mesma unidade de trabalho das rotas
    # dela.
    billing_signups = PostgresSignupRepository(common.engine)
    billing_signup_links = Sha256SignupLinkIssuer()
    billing_owner_accounts = LocalOwnerAccounts(shared.signup)

    return ApplicationDependencies(
        identity=identity.container,
        staff=staff.container,
        scheduling=scheduling.container,
        pos=pos.container,
        catalog=catalog.container,
        inventory=inventory,
        ordering_change_order_status=ChangeOrderStatusUseCase(
            orders=ordering_orders,
            clock=common.clock,
            guard=ordering_access_guard,
        ),
        ordering_close_table_service=CloseTableServiceUseCase(
            services=ordering_services,
            clock=common.clock,
            guard=ordering_access_guard,
        ),
        ordering_create_table=CreateTableUseCase(
            tables=ordering_tables,
            codes=ordering_codes,
            ids=common.id_generator,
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
            ids=common.id_generator,
            clock=common.clock,
            guard=ordering_access_guard,
        ),
        ordering_place_order=PlaceOrderUseCase(
            orders=ordering_orders,
            menu=ordering_menu,
            ids=common.id_generator,
            clock=common.clock,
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
            ids=common.id_generator,
            clock=common.clock,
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
            clock=common.clock,
            guard=ordering_access_guard,
        ),
        ordering_resend_till_order=ResendTillOrderUseCase(
            submissions=ordering_submissions,
            orders=ordering_orders,
            clock=common.clock,
            guard=ordering_access_guard,
        ),
        ordering_settle_till_order=SettleTillOrderUseCase(
            submissions=ordering_submissions,
            orders=ordering_orders,
            clock=common.clock,
            guard=ordering_access_guard,
        ),
        ordering_list_due_till_units=ListDueTillUnitsUseCase(
            submissions=ordering_submissions, clock=common.clock
        ),
        ordering_send_due_orders=SendDueOrdersUseCase(
            submissions=ordering_submissions,
            orders=ordering_orders,
            tables=ordering_tables,
            product_codes=ordering_product_codes,
            till=ordering_till,
            clock=common.clock,
            guard=ordering_access_guard,
        ),
        billing_get_subscription=GetSubscriptionUseCase(
            subscriptions=billing_subscriptions,
            restaurants=billing_restaurants,
            plan=billing_plan,
            clock=common.clock,
            guard=billing_access_guard,
        ),
        billing_list_subscriptions=ListSubscriptionsUseCase(
            subscriptions=billing_subscriptions,
            restaurants=billing_restaurants,
            plan=billing_plan,
            clock=common.clock,
            guard=billing_access_guard,
        ),
        billing_record_payment=RecordPaymentUseCase(
            subscriptions=billing_subscriptions,
            restaurants=billing_restaurants,
            plan=billing_plan,
            clock=common.clock,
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
            clock=common.clock,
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
            ids=common.id_generator,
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
            ids=common.id_generator,
            clock=common.clock,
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
            ids=common.id_generator,
            clock=common.clock,
            guard=delivery_access_guard,
        ),
        delivery_complete_delivery=CompleteDeliveryUseCase(
            deliveries=delivery_deliveries,
            runs=delivery_runs,
            clock=common.clock,
            guard=delivery_access_guard,
        ),
        delivery_fail_delivery=FailDeliveryUseCase(
            deliveries=delivery_deliveries,
            runs=delivery_runs,
            clock=common.clock,
            guard=delivery_access_guard,
        ),
        delivery_list_deliveries=ListDeliveriesUseCase(
            deliveries=delivery_deliveries,
            timezones=delivery_timezones,
            clock=common.clock,
            guard=delivery_access_guard,
        ),
        delivery_erase_customer_data=EraseCustomerDataUseCase(
            deliveries=delivery_deliveries,
            clock=common.clock,
        ),
        delivery_cancel_run=CancelRunUseCase(
            runs=delivery_runs,
            deliveries=delivery_deliveries,
            clock=common.clock,
            guard=delivery_access_guard,
        ),
        delivery_create_run=CreateRunUseCase(
            runs=delivery_runs,
            deliveries=delivery_deliveries,
            couriers=delivery_couriers,
            ids=common.id_generator,
            clock=common.clock,
            guard=delivery_access_guard,
        ),
        delivery_depart_run=DepartRunUseCase(
            runs=delivery_runs,
            deliveries=delivery_deliveries,
            couriers=delivery_couriers,
            clock=common.clock,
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
            clock=common.clock,
            guard=delivery_access_guard,
        ),
        delivery_record_stop_outcome=RecordStopOutcomeUseCase(
            runs=delivery_runs,
            deliveries=delivery_deliveries,
            clock=common.clock,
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
            clock=common.clock,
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
            clock=common.clock,
        ),
        delivery_import_pos_orders=ImportPosOrdersUseCase(
            pos=delivery_pos_orders,
            orders=PostgresPosOrderRepository(common.engine),
            timezones=delivery_timezones,
            ids=common.id_generator,
            clock=common.clock,
            guard=delivery_access_guard,
        ),
        delivery_access_guard=delivery_access_guard,
        hub_get_hub_overview=hub_get_hub_overview,
        hub_access_guard=hub_access_guard,
        billing_request_signup=RequestSignupUseCase(
            signups=billing_signups,
            accounts=billing_owner_accounts,
            link_issuer=billing_signup_links,
            email_sender=common.email_sender,
            id_generator=common.id_generator,
            clock=common.clock,
            limits=SignupLimits(
                per_origin=cfg.signup_max_per_origin,
                per_email=cfg.signup_max_per_email,
                window=SIGNUP_WINDOW,
            ),
            link_ttl=timedelta(hours=cfg.invitation_token_ttl_hours),
            terms_version=cfg.signup_terms_version,
            base_url=cfg.app_base_url,
        ),
        billing_confirm_signup=ConfirmSignupUseCase(
            signups=billing_signups,
            accounts=billing_owner_accounts,
            link_issuer=billing_signup_links,
            plan=billing_plan,
            clock=common.clock,
        ),
        signup_enabled=cfg.signup_enabled,
        billing_get_signup_availability=GetSignupAvailabilityUseCase(
            enabled=cfg.signup_enabled, terms_version=cfg.signup_terms_version
        ),
        billing_issue_charge=IssueChargeUseCase(
            subscriptions=billing_subscriptions,
            restaurants=billing_restaurants,
            plan=billing_plan,
            clock=common.clock,
            guard=billing_access_guard,
            charges=billing_charges,
            id_generator=common.id_generator,
            provider=billing_provider,
        ),
        billing_handle_payment_notice=(
            HandlePaymentNoticeUseCase(
                charges=billing_charges,
                provider=billing_provider,
                plan=billing_plan,
                clock=common.clock,
            )
            if billing_provider is not None
            else None
        ),
        billing_notice_authenticator=(
            NoticeAuthenticator(cfg.asaas_webhook_token.get_secret_value())
            if cfg.asaas_webhook_token is not None
            else None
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
    system_actors = wire_identity_command(engine)
    return CommandDependencies(
        sales_sync=wire_pos_command(
            deps.pos, lambda tenant_id: system_actors.issue("sales_sync", tenant_id=tenant_id)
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
    identity = wire_identity_http(deps.identity)
    staff = wire_staff_http(deps.staff)
    scheduling = wire_scheduling_http(deps.scheduling)
    catalog = wire_catalog_http(deps.catalog)
    stock, invoices, depletion_and_replenishment = wire_inventory_http(deps.inventory)
    pos = wire_pos_http(deps.pos)
    overrides: dict[Callable[..., Any], Callable[..., Any]] = {}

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

    # Hub (Stage 8.2): o guard e o use case.
    overrides.update(
        {
            hub_dependencies_module.get_access_guard: lambda: deps.hub_access_guard,
            hub_router_module._get_get_hub_overview: lambda: deps.hub_get_hub_overview,
        }
    )

    for block in (
        identity,
        staff,
        scheduling,
        catalog,
        stock,
        invoices,
        depletion_and_replenishment,
        pos,
    ):
        overrides.update(block.dependency_overrides)

    return HttpWiring(
        routers=(
            *identity.routers,
            *staff.routers,
            *scheduling.routers,
            *catalog.routers,
            *stock.routers,
            *pos.routers,
            ordering_router_module.router,
            # Sem login (Stage 11.4, ADR 11.4.0001).
            ordering_public_router_module.router,
            ordering_till_router_module.router,
            billing_router_module.router,
            delivery_router_module.router,
            # Sem login (Stage 12.4, ADR 12.4.0001).
            delivery_courier_router_module.router,
            *invoices.routers,
            billing_signup_availability_router_module.router,
            *optional_routers,
            billing_payment_router_module.router,
            *billing_notice_routers,
            timeclock_router_module.router,
            *depletion_and_replenishment.routers,
            hub_router_module.router,
            delivery_pos_import_router_module.router,
        ),
        register_error_handlers=(
            *identity.register_error_handlers,
            *staff.register_error_handlers,
            *scheduling.register_error_handlers,
            *catalog.register_error_handlers,
            *stock.register_error_handlers,
            *pos.register_error_handlers,
            ordering_error_handlers_module.register_ordering_error_handlers,
            billing_error_handlers_module.register_billing_error_handlers,
            delivery_error_handlers_module.register_delivery_error_handlers,
            timeclock_error_handlers_module.register_timeclock_error_handlers,
            hub_error_handlers_module.register_hub_error_handlers,
        ),
        dependency_overrides=overrides,
        write_gate=deps.billing_write_gate,
    )
