"""A baixa do estoque pela venda de um dia, e o que acontece ao refazê-la.

Baixar um dia é fazer o livro dizer, para cada insumo, o que a venda dele consumiu. Refazer é a
mesma conta contra o que o livro já diz: o insumo que não mudou fica como está, e o que mudou
tem o lançamento anterior estornado e um novo no lugar. Por isso repetir não soma.

**A contagem encerra o insumo naquele dia** (ADR 9.6.0001 §3). Quem contou depois do dia vendido
viu a prateleira já sem o que foi consumido, e o saldo está certo com ou sem a baixa: lançar ou
corrigir de novo tiraria a mesma quantidade duas vezes. É a regra do estorno (ADR 9.2.0001 §5) e
da nota (ADR 9.4.0001 §5), mas por insumo: os outros insumos do dia seguem.
"""

import dataclasses
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

from restaurant_hub.features.inventory.domain.entities.stock_entry import EntryStamp, StockEntry
from restaurant_hub.features.inventory.domain.entities.stock_position import (
    EntryHistory,
    StockPosition,
)
from restaurant_hub.features.inventory.domain.value_objects.identifiers import (
    IngredientId,
    TenantId,
    UnitId,
)
from restaurant_hub.features.inventory.domain.value_objects.measure import Quantity
from restaurant_hub.features.inventory.domain.value_objects.sales_day_origin import SalesDayOrigin


@dataclass(frozen=True)
class SalesDayAddress:
    """O dia de venda de uma unidade: o que se baixa, inteiro."""

    tenant_id: TenantId
    unit_id: UnitId
    day: date


@dataclass(frozen=True)
class SalesDepletion:
    """O registro de que o dia foi baixado.

    Attributes:
        address: o dia.
        revision: quantas vezes a baixa mudou, a partir de 1.
        first_at: quando o dia foi baixado pela primeira vez.
        stamp: quem fez a última mudança, e quando.
    """

    address: SalesDayAddress
    revision: int
    first_at: datetime
    stamp: EntryStamp


@dataclass(frozen=True)
class DayLedger:
    """O livro de um insumo, visto do dia de venda.

    Attributes:
        position: a ponta do livro.
        depletion: o último lançamento de venda deste dia, estornado ou não; `None` se não há.
        last_counted_at: quando o insumo foi contado pela última vez, ou `None`.
    """

    position: StockPosition
    depletion: EntryHistory | None = None
    last_counted_at: datetime | None = None

    @property
    def active(self) -> EntryHistory | None:
        """O lançamento do dia que está valendo."""
        return None if self.depletion is None or self.depletion.reversed else self.depletion


type DayLedgers = Mapping[IngredientId, DayLedger]


@dataclass(frozen=True)
class IngredientDepletion:
    """Um insumo na baixa do dia.

    Attributes:
        consumed: o que a venda e as fichas de agora dizem que saiu.
        depleted: o que o livro tem baixado por este dia.
        counted: uma contagem encerrou o insumo neste dia; `depleted` não muda mais.
        balance: o saldo do insumo.
    """

    ingredient_id: IngredientId
    consumed: Decimal
    depleted: Decimal
    counted: bool
    balance: Decimal

    @property
    def pending(self) -> bool:
        """Baixar o dia mudaria o livro deste insumo."""
        return self.consumed != self.depleted and not self.counted


@dataclass(frozen=True)
class SalesDayConsumption:
    """O que um dia de venda consumiu, pronto para comparar com o livro.

    Attributes:
        address: o dia.
        ends_at: a partir de quando uma contagem já viu o consumo do dia inteiro.
        quantities: o total de cada insumo, na escala da medida dele; zero não aparece.
    """

    address: SalesDayAddress
    ends_at: datetime
    quantities: Mapping[IngredientId, Quantity]

    def compare(
        self, depletion: SalesDepletion | None, ledgers: DayLedgers
    ) -> tuple[IngredientDepletion, ...]:
        """O consumido e o baixado, insumo a insumo; some quem não tem nem um nem outro."""
        settled_at = self.ends_at if depletion is None else min(self.ends_at, depletion.first_at)
        lines = []
        for ingredient_id, ledger in sorted(ledgers.items()):
            quantity, active = self.quantities.get(ingredient_id), ledger.active
            consumed = quantity.amount if quantity is not None else Decimal(0)
            depleted = -active.entry.delta if active is not None else Decimal(0)
            if consumed or depleted:
                lines.append(
                    IngredientDepletion(
                        ingredient_id=ingredient_id,
                        consumed=consumed,
                        depleted=depleted,
                        counted=_counted(ledger, settled_at),
                        balance=ledger.position.balance,
                    )
                )
        return tuple(lines)

    def deplete(
        self, depletion: SalesDepletion | None, ledgers: DayLedgers, stamp: EntryStamp
    ) -> "DepletedDay":
        """Leva o livro ao consumo do dia, com os lançamentos que faltarem para isso."""
        revision = 1 if depletion is None else depletion.revision + 1
        entries: list[StockEntry] = []
        lines = []
        for line in self.compare(depletion, ledgers):
            if not line.pending:
                lines.append(line)
                continue
            ledger = ledgers[line.ingredient_id]
            position = ledger.position
            if ledger.active is not None:
                entries.append(position.reverse_sale(ledger.active, stamp))
                position = StockPosition.after(entries[-1])
            quantity = self.quantities.get(line.ingredient_id)
            if quantity is None:
                continue  # saiu do dia: estornado, não tem mais nem consumo nem baixa
            origin = SalesDayOrigin(self.address.day, revision)
            entries.append(position.sell(quantity, stamp, origin))
            position = StockPosition.after(entries[-1])
            lines.append(
                dataclasses.replace(line, depleted=line.consumed, balance=position.balance)
            )
        if depletion is None:
            depletion = SalesDepletion(self.address, revision, stamp.recorded_at, stamp)
        elif entries:
            depletion = dataclasses.replace(depletion, revision=revision, stamp=stamp)
        return DepletedDay(depletion, tuple(entries), tuple(lines))


@dataclass(frozen=True)
class DepletedDay:
    """O dia baixado: o registro, os lançamentos a gravar e como cada insumo ficou."""

    depletion: SalesDepletion
    entries: tuple[StockEntry, ...]
    ingredients: tuple[IngredientDepletion, ...]


def _counted(ledger: DayLedger, settled_at: datetime) -> bool:
    """Se uma contagem já viu a prateleira sem o consumo deste dia.

    Com o lançamento do dia no livro, quem responde é a ordem do livro, que é exata. Sem ele,
    resta comparar o instante da contagem com o fim do dia, ou com a primeira baixa, se ela veio
    antes: o insumo que entrou na ficha depois também não se baixa por cima de uma contagem.
    """
    if ledger.active is not None:
        return ledger.active.counted_after
    return ledger.last_counted_at is not None and ledger.last_counted_at >= settled_at
