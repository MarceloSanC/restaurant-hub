"""Dados das leis da baixa pela venda do dia, e a baixa como o use case a faz."""

from datetime import UTC, date, datetime

from restaurant_hub.features.inventory.application.ports.out.sales_depletion_repository import (
    SalesDepletionRepository,
)
from restaurant_hub.features.inventory.domain.entities.sales_depletion import (
    DepletedDay,
    SalesDayAddress,
    SalesDayConsumption,
)
from restaurant_hub.features.inventory.domain.entities.stock_entry import EntryStamp
from restaurant_hub.features.inventory.domain.value_objects.identifiers import IngredientId
from tests.contract.features.inventory.support import STAMP as WITH_NOTE
from tests.contract.features.inventory.support import T1, U1, kg

# A baixa não tem observação.
STAMP = EntryStamp(WITH_NOTE.recorded_by, WITH_NOTE.recorded_at)
DAY = SalesDayAddress(T1, U1, date(2026, 12, 27))
# Depois das contagens de `STAMP`: sem o lançamento do dia, elas não encerram o insumo.
_ENDS_AT = datetime(2026, 12, 30, tzinfo=UTC)


def ids(*ingredient_ids: str) -> frozenset[IngredientId]:
    return frozenset(IngredientId(id_) for id_ in ingredient_ids)


def consumption(*items: tuple[str, str], day: SalesDayAddress = DAY) -> SalesDayConsumption:
    """O consumo do dia com os pares (insumo, quantidade em kg)."""
    return SalesDayConsumption(day, _ENDS_AT, {IngredientId(i): kg(q) for i, q in items})


def deplete(
    depletions: SalesDepletionRepository,
    *items: tuple[str, str],
    day: SalesDayAddress = DAY,
    stamp: EntryStamp = STAMP,
) -> DepletedDay:
    """Baixa, ou refaz, o dia."""
    consumed = consumption(*items, day=day)
    return depletions.replace_day(
        day,
        frozenset(consumed.quantities),
        lambda depletion, ledgers: consumed.deplete(depletion, ledgers, stamp),
    )
