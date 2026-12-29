"""O ambiente dos use cases de pos sobre os fakes."""

from dataclasses import dataclass, field
from typing import Any

from restaurant_hub.features.pos.application.ports.out.access_guard import PERMISSION_MANAGE_SALES
from restaurant_hub.features.pos.application.use_cases.import_sales_file import (
    ImportSalesFileUseCase,
)
from restaurant_hub.features.pos.application.use_cases.read_sales_day import ReadSalesDayUseCase
from restaurant_hub.features.pos.application.use_cases.read_sales_month import (
    ReadSalesMonthUseCase,
)
from tests.contract.features.pos.support import NOW, T1, U1
from tests.fakes.features.pos.in_memory_access_guard import InMemoryAccessGuard
from tests.fakes.features.pos.in_memory_sales_day_repository import InMemorySalesDayRepository
from tests.fakes.shared.fake_clock import FakeClock

HEADER = "dia;codigo;nome;quantidade;valor_total"


def sheet(*lines: str, header: str = HEADER) -> bytes:
    """O arquivo em UTF-8, com o cabeçalho do modelo."""
    return "\r\n".join((header, *lines, "")).encode()


@dataclass
class World:
    """Os fakes, com a gerente `ana` autorizada na unidade `u1`."""

    guard: InMemoryAccessGuard = field(default_factory=InMemoryAccessGuard)
    sales: InMemorySalesDayRepository = field(default_factory=InMemorySalesDayRepository)
    clock: FakeClock = field(default_factory=lambda: FakeClock(NOW))
    actor: Any = None

    def __post_init__(self) -> None:
        self.actor = self.guard.issue("ana", T1)
        self.guard.grant(PERMISSION_MANAGE_SALES, tenant_id=T1, unit_id=U1)

    def use_cases(self) -> dict[str, Any]:
        """Todos os use cases do BC, pelo nome do módulo."""
        return {
            "import_sales_file": ImportSalesFileUseCase(self.sales, self.clock, self.guard),
            "read_sales_day": ReadSalesDayUseCase(self.sales, self.guard),
            "read_sales_month": ReadSalesMonthUseCase(self.sales, self.guard),
        }
