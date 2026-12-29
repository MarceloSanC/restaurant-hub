"""A mesa e o atendimento lidos **com a linha travada**, dentro da transação de quem grava.

É o que torna uma operação só o "lê, decide e grava" dos três repositórios (ADR 11.2.0001 §1): abrir
e desativar travam a mesma linha de `dining_tables`; pedir e encerrar, a mesma de `table_services`.
Em `READ COMMITTED`, quem esperou relê a linha já com o que o outro gravou.
"""

from sqlalchemy import Connection, select

from restaurant_hub.features.ordering.adapters.out.postgres import mappers
from restaurant_hub.features.ordering.adapters.out.postgres.tables import (
    dining_tables,
    table_services,
)
from restaurant_hub.features.ordering.application.errors import (
    DiningTableNotFoundError,
    TableServiceNotFoundError,
)
from restaurant_hub.features.ordering.domain.entities.dining_table import DiningTable
from restaurant_hub.features.ordering.domain.entities.table_service import TableService
from restaurant_hub.features.ordering.domain.value_objects.identifiers import (
    DiningTableId,
    TableServiceId,
    TenantId,
    UnitId,
)


def locked_table(
    connection: Connection, tenant_id: TenantId, unit_id: UnitId, table_id: DiningTableId
) -> DiningTable:
    """A mesa da unidade, travada até o fim da transação.

    Raises:
        DiningTableNotFoundError: a unidade não tem esta mesa.
    """
    row = connection.execute(
        select(dining_tables)
        .where(
            dining_tables.c.tenant_id == tenant_id,
            dining_tables.c.unit_id == unit_id,
            dining_tables.c.id == table_id,
        )
        .with_for_update()
    ).one_or_none()
    if row is None:
        raise DiningTableNotFoundError(table_id)
    return mappers.row_to_table(row)


def locked_service(
    connection: Connection, tenant_id: TenantId, unit_id: UnitId, service_id: TableServiceId
) -> TableService:
    """O atendimento da unidade, travado até o fim da transação.

    Raises:
        TableServiceNotFoundError: a unidade não tem este atendimento.
    """
    row = connection.execute(
        select(table_services)
        .where(
            table_services.c.tenant_id == tenant_id,
            table_services.c.unit_id == unit_id,
            table_services.c.id == service_id,
        )
        .with_for_update()
    ).one_or_none()
    if row is None:
        raise TableServiceNotFoundError(service_id)
    return mappers.row_to_service(row)
