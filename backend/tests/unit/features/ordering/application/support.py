"""O ambiente dos use cases de ordering sobre os fakes."""

from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from restaurant_hub.features.ordering.application.dtos.commands import OrderLine
from restaurant_hub.features.ordering.application.ports.out.access_guard import (
    PERMISSION_MANAGE_TABLES,
    PERMISSION_OPERATE_ORDERING,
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
from restaurant_hub.features.ordering.application.use_cases.create_table import CreateTableUseCase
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
from restaurant_hub.features.ordering.application.use_cases.list_tables import ListTablesUseCase
from restaurant_hub.features.ordering.application.use_cases.list_till_orders import (
    ListTillOrdersUseCase,
)
from restaurant_hub.features.ordering.application.use_cases.open_table_service import (
    OpenTableServiceUseCase,
)
from restaurant_hub.features.ordering.application.use_cases.place_customer_order import (
    PlaceCustomerOrderUseCase,
)
from restaurant_hub.features.ordering.application.use_cases.place_order import PlaceOrderUseCase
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
from restaurant_hub.features.ordering.application.use_cases.update_table import UpdateTableUseCase
from restaurant_hub.features.ordering.domain.entities.dining_table import DiningTable
from restaurant_hub.features.ordering.domain.entities.table_service import TableService
from restaurant_hub.features.ordering.domain.entities.till_submission import TillSubmission
from restaurant_hub.features.ordering.domain.value_objects.identifiers import (
    DiningTableId,
    OrderId,
    ProductId,
    TableServiceId,
    TenantId,
    UnitId,
)
from restaurant_hub.features.ordering.domain.value_objects.order_author import OrderAuthor
from restaurant_hub.features.ordering.domain.value_objects.order_item import OrderItem
from restaurant_hub.features.ordering.domain.value_objects.price import Price
from restaurant_hub.features.ordering.domain.value_objects.table_code import TableCode
from tests.fakes.features.ordering.fake_module_switch import FakeModuleSwitch
from tests.fakes.features.ordering.fake_table_code_generator import FakeTableCodeGenerator
from tests.fakes.features.ordering.fake_write_permit import FakeWritePermit
from tests.fakes.features.ordering.in_memory_access_guard import InMemoryAccessGuard
from tests.fakes.features.ordering.in_memory_author_names import InMemoryAuthorNames
from tests.fakes.features.ordering.in_memory_dining_table_repository import (
    InMemoryDiningTableRepository,
)
from tests.fakes.features.ordering.in_memory_menu import InMemoryMenu
from tests.fakes.features.ordering.in_memory_order_repository import InMemoryOrderRepository
from tests.fakes.features.ordering.in_memory_product_codes import InMemoryProductCodes
from tests.fakes.features.ordering.in_memory_store import InMemoryStore
from tests.fakes.features.ordering.in_memory_table_service_repository import (
    InMemoryTableServiceRepository,
)
from tests.fakes.features.ordering.in_memory_till import InMemoryTill
from tests.fakes.features.ordering.in_memory_till_submission_repository import (
    InMemoryTillSubmissionRepository,
)
from tests.fakes.shared.fake_clock import FakeClock
from tests.fakes.shared.fake_id_generator import FakeIdGenerator
from tests.fakes.shared.fake_request_limiter import FakeRequestLimiter

T1, U1 = TenantId("t1"), UnitId("u1")
# A mesa livre, a ocupada (com o atendimento e um pedido recebido) e a desativada.
FREE, BUSY, OFF = DiningTableId("m1"), DiningTableId("m2"), DiningTableId("m3")
S1, O1 = TableServiceId("s1"), OrderId("o1")
NOW = datetime(2026, 12, 28, 20, tzinfo=UTC)
LIMITS = PublicLimits(per_origin=50, refused_per_origin=45, per_table=40, orders_per_table=10)


def line(product: str = "p1", quantity: int = 1, note: str | None = None) -> OrderLine:
    return OrderLine(ProductId(product), quantity, note)


def seed_code(table_id: str) -> TableCode:
    """O código com que a mesa nasce no `World`."""
    return TableCode(f"seed-{table_id}-".ljust(22, "x"))


@dataclass
class World:
    """Os fakes, com três mesas na unidade `u1` e a `ana` autorizada nela.

    A unidade vende a moqueca (`p1`) e o suco (`p2`), e o módulo de pedidos está ligado. Não há PDV:
    `till.connected` nasce vazio, como o de quem não tem caixa ligado.
    """

    guard: InMemoryAccessGuard = field(default_factory=InMemoryAccessGuard)
    store: InMemoryStore = field(default_factory=InMemoryStore)
    menu: InMemoryMenu = field(default_factory=InMemoryMenu)
    codes: FakeTableCodeGenerator = field(default_factory=FakeTableCodeGenerator)
    clock: FakeClock = field(default_factory=lambda: FakeClock(NOW))
    ids: FakeIdGenerator = field(default_factory=FakeIdGenerator)
    modules: FakeModuleSwitch = field(default_factory=lambda: FakeModuleSwitch(T1))
    permit: FakeWritePermit = field(default_factory=FakeWritePermit)
    limiter: FakeRequestLimiter = field(default_factory=FakeRequestLimiter)
    till: InMemoryTill = field(default_factory=InMemoryTill)
    product_codes: InMemoryProductCodes = field(default_factory=InMemoryProductCodes)
    authors: InMemoryAuthorNames = field(default_factory=InMemoryAuthorNames)
    actor: Any = None

    def __post_init__(self) -> None:
        self.tables = InMemoryDiningTableRepository(self.store)
        self.services = InMemoryTableServiceRepository(self.store)
        self.orders = InMemoryOrderRepository(self.store)
        self.submissions = InMemoryTillSubmissionRepository(self.store)
        self.actor = self.guard.issue("ana", T1)
        self.guard.grant(PERMISSION_OPERATE_ORDERING, tenant_id=T1, unit_id=U1)
        self.guard.grant(PERMISSION_MANAGE_TABLES, tenant_id=T1, unit_id=U1)
        for table_id, name in ((FREE, "1"), (BUSY, "2"), (OFF, "3")):
            code = seed_code(table_id)
            self.tables.add(DiningTable(table_id, T1, U1, name, code, active=table_id != OFF))
        self.menu.sell(T1, U1, "p1", "Moqueca", "89.90")
        self.menu.sell(T1, U1, "p2", "Suco", "7.50")
        service = TableService(S1, T1, U1, BUSY, "bia", NOW)
        self.store.services[S1] = service
        water = OrderItem(ProductId("p9"), "Água", Price(Decimal("5.00")), 2)
        self.store.orders[O1] = service.place_order(
            O1, author=OrderAuthor.table(), items=(water,), at=NOW
        )

    def use_cases(self) -> dict[str, Any]:
        """Todos os use cases do BC, pelo nome do módulo."""
        guard, tables, services, orders = self.guard, self.tables, self.services, self.orders
        submissions, codes, clock = self.submissions, self.product_codes, self.clock
        access = TableAccess(tables, self.modules, self.permit, self.limiter, LIMITS)
        return {
            "change_order_status": ChangeOrderStatusUseCase(orders, self.clock, guard),
            "close_table_service": CloseTableServiceUseCase(services, self.clock, guard),
            "create_table": CreateTableUseCase(tables, self.codes, self.ids, guard),
            "get_customer_menu": GetCustomerMenuUseCase(access, services, self.menu),
            "get_customer_orders": GetCustomerOrdersUseCase(access, services, orders),
            "get_table_service": GetTableServiceUseCase(
                services, tables, orders, self.authors, guard
            ),
            "get_till_sending": GetTillSendingUseCase(self.till, guard),
            "hold_till_order": HoldTillOrderUseCase(submissions, orders, guard),
            "list_due_till_units": ListDueTillUnitsUseCase(submissions, clock),
            "list_kitchen_queue": ListKitchenQueueUseCase(orders, tables, self.authors, guard),
            "list_tables": ListTablesUseCase(tables, services, guard),
            "list_till_orders": ListTillOrdersUseCase(
                submissions, orders, tables, codes, clock, guard
            ),
            "open_table_service": OpenTableServiceUseCase(services, self.ids, self.clock, guard),
            "place_customer_order": PlaceCustomerOrderUseCase(
                access, services, orders, self.menu, self.ids, clock, self.till
            ),
            "place_order": PlaceOrderUseCase(orders, self.menu, self.ids, clock, self.till, guard),
            "resend_till_order": ResendTillOrderUseCase(submissions, orders, clock, guard),
            "rotate_table_code": RotateTableCodeUseCase(tables, self.codes, guard),
            "send_due_orders": SendDueOrdersUseCase(
                submissions, orders, tables, codes, self.till, clock, guard
            ),
            "settle_till_order": SettleTillOrderUseCase(submissions, orders, clock, guard),
            "update_table": UpdateTableUseCase(tables, guard),
        }

    def to_till(self, order_id: OrderId = O1) -> TillSubmission:
        """Põe o pedido na fila do caixa, como se a unidade tivesse o PDV ligado ao lançá-lo."""
        self.till.connected.add((T1, U1))
        self.product_codes.codes |= {"p1": "PDV-1", "p2": "PDV-2", "p9": "PDV-9"}
        submission = TillSubmission.of(self.store.orders[order_id])
        self.store.submissions[order_id] = submission
        return submission

    def run(self, name: str, command: object) -> Any:  # noqa: ANN401 — cada um devolve o seu
        """Executa o use case de nome `name`."""
        return self.use_cases()[name].execute(command)
