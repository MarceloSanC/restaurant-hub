"""Adapter Postgres de `DeliveryRunRepository` — L-RU1 a L-RU6 (ADR 12.3.0001).

**A ordem dos locks é uma só: as entregas, por id, e depois a saída.** Entram também as que a
gravação **retira**: o índice único faz esperar por quem as apagou e ainda não confirmou, e duas
saídas que trocassem entregas entre si se travariam mutuamente.
"""

from collections.abc import Callable, Sequence
from datetime import datetime
from itertools import groupby

from sqlalchemy import ColumnElement, Connection, Engine, func, or_, select

from restaurant_hub.features.delivery.adapters.out.postgres import mappers
from restaurant_hub.features.delivery.adapters.out.postgres._versioned_update import (
    write_over_previous_version,
)
from restaurant_hub.features.delivery.adapters.out.postgres.delivery_repository import (
    write_delivery,
)
from restaurant_hub.features.delivery.adapters.out.postgres.storage_errors import (
    DeliveryStorageError,
    without_row_data,
)
from restaurant_hub.features.delivery.adapters.out.postgres.tables import (
    ACTIVE_DELIVERY_INDEX,
    delivery_run_stops,
    delivery_runs,
)
from restaurant_hub.features.delivery.adapters.out.postgres.tables import (
    deliveries as deliveries_table,
)
from restaurant_hub.features.delivery.application.errors import (
    DeliveryInOpenRunError,
    RunNotFoundError,
    RunVersionConflictError,
)
from restaurant_hub.features.delivery.domain.entities.delivery import Delivery
from restaurant_hub.features.delivery.domain.entities.delivery_run import DeliveryRun
from restaurant_hub.features.delivery.domain.value_objects.identifiers import (
    RunId,
    TenantId,
    UnitId,
)


def write_closed_delivery(
    connection: Connection, delivery: Delivery, settle: Callable[[DeliveryRun], DeliveryRun]
) -> None:
    """L-RU4, na transação de quem chama — aqui e na importação do PDV (L-PO3)."""
    write_delivery(connection, delivery)
    run = _locked_open_run_with(connection, delivery)
    if run is not None:
        _replace_run(connection, settle(run))


class PostgresDeliveryRunRepository:
    """Implementação PostgreSQL do port `DeliveryRunRepository`. Uma transação por método."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def add(self, run: DeliveryRun, deliveries: Sequence[Delivery]) -> None:
        """L-RU2 e L-RU3."""

        def write(connection: Connection) -> None:
            _lock_deliveries(connection, run)
            _write_deliveries(connection, deliveries)
            connection.execute(delivery_runs.insert().values(mappers.run_to_row(run)))
            _insert_stops(connection, run)

        self._write("inserir saída", write)

    def update(self, run: DeliveryRun, deliveries: Sequence[Delivery]) -> None:
        """L-RU2 e L-RU3."""

        def write(connection: Connection) -> None:
            _lock_deliveries(connection, run)
            _write_deliveries(connection, deliveries)
            _replace_run(connection, run)

        self._write("gravar saída", write)

    def close_delivery(
        self, delivery: Delivery, settle: Callable[[DeliveryRun], DeliveryRun]
    ) -> None:
        """L-RU4 — depois de `write_delivery`, a entrega não entra em saída nenhuma até o commit."""

        self._write(
            "encerrar entrega",
            lambda connection: write_closed_delivery(connection, delivery, settle),
        )

    def find_by_id(self, tenant_id: TenantId, unit_id: UnitId, run_id: RunId) -> DeliveryRun | None:
        """L-RU1."""
        with self._engine.connect() as connection:
            return _find(connection, tenant_id, unit_id, run_id)

    def list_created_between(
        self, tenant_id: TenantId, unit_id: UnitId, start: datetime, end: datetime
    ) -> tuple[DeliveryRun, ...]:
        """L-RU5."""
        with self._engine.connect() as connection:
            return _select_runs(
                connection,
                delivery_runs.c.tenant_id == tenant_id,
                delivery_runs.c.unit_id == unit_id,
                delivery_runs.c.created_at >= start,
                delivery_runs.c.created_at < end,
            )

    def list_open_created_before(
        self, tenant_id: TenantId, unit_id: UnitId, before: datetime, limit: int
    ) -> tuple[tuple[DeliveryRun, ...], int]:
        """L-RU6 — o corte é em saídas, e por isso vem antes da junção com as paradas."""
        with self._engine.connect() as connection:
            # As duas leituras enxergam o mesmo instante: a encerrada entre elas voltaria aqui.
            connection.execution_options(isolation_level="REPEATABLE READ")
            newest = connection.execute(
                select(delivery_runs.c.id, func.count().over().label("total"))
                .where(
                    delivery_runs.c.tenant_id == tenant_id,
                    delivery_runs.c.unit_id == unit_id,
                    delivery_runs.c.created_at < before,
                    delivery_runs.c.finished_at.is_(None),
                )
                .order_by(delivery_runs.c.created_at.desc(), delivery_runs.c.id.collate("C").desc())
                .limit(limit)
            ).all()
            if not newest:
                return (), 0
            runs = _select_runs(connection, delivery_runs.c.id.in_([row.id for row in newest]))
        return runs, newest[0].total

    def _write(self, operation: str, write: Callable[[Connection], None]) -> None:
        def in_one_transaction() -> None:
            with self._engine.begin() as connection:
                write(connection)

        try:
            without_row_data(operation, in_one_transaction)
        except DeliveryStorageError as error:
            if error.constraint == ACTIVE_DELIVERY_INDEX:
                raise DeliveryInOpenRunError from error
            raise


def _lock_deliveries(connection: Connection, run: DeliveryRun) -> None:
    """Trava as entregas que a saída tem e as que passa a ter, sempre na mesma ordem."""
    held = select(delivery_run_stops.c.delivery_id).where(delivery_run_stops.c.run_id == run.id)
    connection.execute(
        select(deliveries_table.c.id)
        .where(or_(deliveries_table.c.id.in_(run.delivery_ids), deliveries_table.c.id.in_(held)))
        .order_by(deliveries_table.c.id)
        .with_for_update(key_share=True)
    )


def _write_deliveries(connection: Connection, deliveries: Sequence[Delivery]) -> None:
    for delivery in deliveries:
        write_delivery(connection, delivery)


def _replace_run(connection: Connection, run: DeliveryRun) -> None:
    """Grava a saída sobre a versão anterior e reescreve as paradas."""
    refused = write_over_previous_version(connection, delivery_runs, mappers.run_to_row(run))
    if refused is not None:
        if refused.current is None:
            raise RunNotFoundError(run.id)
        raise RunVersionConflictError(run.version - 1, refused.current)
    connection.execute(delivery_run_stops.delete().where(delivery_run_stops.c.run_id == run.id))
    _insert_stops(connection, run)


def _insert_stops(connection: Connection, run: DeliveryRun) -> None:
    rows = mappers.stops_to_rows(run)
    if rows:
        connection.execute(delivery_run_stops.insert(), rows)


def _locked_open_run_with(connection: Connection, delivery: Delivery) -> DeliveryRun | None:
    """A saída aberta que leva a entrega, travada e relida **depois** da trava.

    A leitura que a acha é anterior à espera: enquanto ela dura, outra gravação pode ter tirado a
    entrega da saída, ou a cancelado.
    """
    run_id = connection.execute(
        select(delivery_run_stops.c.run_id).where(
            delivery_run_stops.c.tenant_id == delivery.tenant_id,
            delivery_run_stops.c.unit_id == delivery.unit_id,
            delivery_run_stops.c.delivery_id == delivery.id,
            delivery_run_stops.c.active,
        )
    ).scalar_one_or_none()
    if run_id is None:
        return None
    connection.execute(
        select(delivery_runs.c.id).where(delivery_runs.c.id == run_id).with_for_update()
    )
    run = _find(connection, delivery.tenant_id, delivery.unit_id, RunId(run_id))
    holds = run is not None and run.status.is_open and delivery.id in run.delivery_ids
    return run if holds else None


def _find(
    connection: Connection, tenant_id: TenantId, unit_id: UnitId, run_id: RunId
) -> DeliveryRun | None:
    found = _select_runs(
        connection,
        delivery_runs.c.tenant_id == tenant_id,
        delivery_runs.c.unit_id == unit_id,
        delivery_runs.c.id == run_id,
    )
    return found[0] if found else None


def _select_runs(connection: Connection, *where: ColumnElement[bool]) -> tuple[DeliveryRun, ...]:
    """As saídas com as paradas numa consulta só: em duas, uma mudança caberia no meio."""
    stops = delivery_run_stops
    rows = connection.execute(
        select(
            delivery_runs,
            stops.c.delivery_id,
            stops.c.outcome,
            stops.c.not_delivered_reason,
            stops.c.settled_by,
            stops.c.finished_at.label("stop_finished_at"),
        )
        .select_from(delivery_runs.outerjoin(stops, stops.c.run_id == delivery_runs.c.id))
        .where(*where)
        .order_by(delivery_runs.c.created_at, delivery_runs.c.id.collate("C"), stops.c.position)
    ).all()
    return tuple(mappers.rows_to_run(list(group)) for _, group in groupby(rows, lambda r: r.id))
