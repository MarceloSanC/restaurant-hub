"""Adapter Postgres de `CourierLinkRepository` — L-CL1 a L-CL3. Uma transação por método."""

from sqlalchemy import ColumnElement, Engine, select
from sqlalchemy.dialects.postgresql import insert

from restaurant_hub.features.delivery.adapters.out.postgres import mappers
from restaurant_hub.features.delivery.adapters.out.postgres.storage_errors import (
    without_row_data,
)
from restaurant_hub.features.delivery.adapters.out.postgres.tables import courier_links
from restaurant_hub.features.delivery.domain.entities.courier_link import CourierLink
from restaurant_hub.features.delivery.domain.value_objects.identifiers import (
    RunId,
    TenantId,
    UnitId,
)


class PostgresCourierLinkRepository:
    """Implementação PostgreSQL do port `CourierLinkRepository`."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def save(self, link: CourierLink) -> None:
        """L-CL1 — uma instrução: de duas trocas simultâneas, vale a última."""
        row = mappers.courier_link_to_row(link)
        changed = {column: row[column] for column in ("courier_id", "fingerprint", "issued_at")}

        def write() -> None:
            with self._engine.begin() as connection:
                connection.execute(
                    insert(courier_links)
                    .values(row)
                    .on_conflict_do_update(index_elements=[courier_links.c.run_id], set_=changed)
                )

        without_row_data("gravar link do entregador", write)

    def delete(self, tenant_id: TenantId, unit_id: UnitId, run_id: RunId) -> None:
        """L-CL2."""
        with self._engine.begin() as connection:
            connection.execute(courier_links.delete().where(*_of_run(tenant_id, unit_id, run_id)))

    def find_by_run(
        self, tenant_id: TenantId, unit_id: UnitId, run_id: RunId
    ) -> CourierLink | None:
        """L-CL2."""
        return self._find(*_of_run(tenant_id, unit_id, run_id))

    def find_by_fingerprint(self, fingerprint: str) -> CourierLink | None:
        """L-CL3."""
        return self._find(courier_links.c.fingerprint == fingerprint)

    def _find(self, *where: ColumnElement[bool]) -> CourierLink | None:
        with self._engine.connect() as connection:
            row = connection.execute(select(courier_links).where(*where)).one_or_none()
        return None if row is None else mappers.row_to_courier_link(row)


def _of_run(tenant_id: TenantId, unit_id: UnitId, run_id: RunId) -> tuple[ColumnElement[bool], ...]:
    return (
        courier_links.c.tenant_id == tenant_id,
        courier_links.c.unit_id == unit_id,
        courier_links.c.run_id == run_id,
    )
