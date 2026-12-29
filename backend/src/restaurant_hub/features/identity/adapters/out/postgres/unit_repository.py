"""Adapter Postgres de `UnitRepository`.

Mesma fronteira transacional do `PostgresRestaurantRepository` — ver o docstring
daquele módulo: transação própria fora de unidade de trabalho, a da unidade dentro.

Nota sobre erro: a unidade referencia o restaurante por FK, e restaurante
inexistente estoura `fk_units_restaurant`. Essa violação **não** é traduzida
(concept §7 Decisão 7): o `CreateUnitUseCase` da 2.2 já checa a existência do
restaurante antes de gravar e levanta `RestaurantNotFoundError`, então uma FK que
estoura aqui significa concorrência exótica ou bug — e vesti-la de erro de negócio
esconderia o defeito atrás de um 4xx plausível.
"""

from sqlalchemy import Connection, Engine, select
from sqlalchemy.exc import IntegrityError

from restaurant_hub.features.identity.adapters.out.postgres import mappers
from restaurant_hub.features.identity.adapters.out.postgres.integrity_errors import (
    translate,
)
from restaurant_hub.features.identity.adapters.out.postgres.tables import units
from restaurant_hub.features.identity.adapters.out.postgres.unit_connection import (
    for_read,
    for_write,
)
from restaurant_hub.features.identity.application.errors import UnitNotFoundError
from restaurant_hub.features.identity.domain.entities.unit import Unit
from restaurant_hub.features.identity.domain.value_objects.identifiers import (
    RestaurantId,
    UnitId,
)


class PostgresUnitRepository:
    """Implementação PostgreSQL do port `UnitRepository`."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def add(self, unit: Unit) -> None:
        """Insere uma unidade. Id já gravado levanta `UnitAlreadyExistsError`."""
        try:
            with for_write(self._engine) as connection:
                self._add(connection, unit)
        except IntegrityError as error:
            raise translate(error, unit.id) from error

    def update_timezone(self, unit: Unit) -> None:
        """`UPDATE` do fuso por (restaurante, unidade); `rowcount == 0` é unidade ausente.

        O `rowcount`, e não um `SELECT` antes, faz da checagem e da escrita a mesma
        instrução, como em `PostgresUserRepository.set_password_hash`.
        """
        self._update(unit, timezone=unit.timezone)

    def update_name(self, unit: Unit) -> None:
        """`UPDATE` do nome, com o endereço e a recusa de `update_timezone`."""
        self._update(unit, name=unit.name)

    def _update(self, unit: Unit, **values: str) -> None:
        with for_write(self._engine) as connection:
            result = connection.execute(
                units.update()
                .where(units.c.id == unit.id, units.c.restaurant_id == unit.restaurant_id)
                .values(**values)
            )
            if result.rowcount == 0:
                raise UnitNotFoundError(unit.id)

    def find_by_id(self, unit_id: UnitId) -> Unit | None:
        with for_read(self._engine) as connection:
            return self._find_by_id(connection, unit_id)

    def list_by_restaurant(self, restaurant_id: RestaurantId) -> tuple[Unit, ...]:
        # Sem `ORDER BY`: o port não promete ordem (o consumidor ordena). Sem índice
        # em `restaurant_id` — varre `units` (ADR 0.0.0026 §Decision 5).
        with for_read(self._engine) as connection:
            rows = connection.execute(
                select(units).where(units.c.restaurant_id == restaurant_id)
            ).all()
            return tuple(mappers.row_to_unit(row) for row in rows)

    # ---- núcleo sobre `Connection` (a mesma dentro ou fora da unidade de trabalho) ----

    def _add(self, connection: Connection, unit: Unit) -> None:
        connection.execute(units.insert().values(**mappers.unit_to_row(unit)))

    def _find_by_id(self, connection: Connection, unit_id: UnitId) -> Unit | None:
        row = connection.execute(select(units).where(units.c.id == unit_id)).one_or_none()
        return mappers.row_to_unit(row) if row is not None else None
