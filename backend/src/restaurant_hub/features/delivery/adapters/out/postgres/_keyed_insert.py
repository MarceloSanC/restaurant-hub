"""A inserção que não se repete, comum a entregadores e entregas (L-CO4, L-DE7).

Uma instrução só: de dois envios simultâneos com a mesma chave, o segundo espera o primeiro
confirmar, não insere, e o `SELECT` seguinte já enxerga a linha dele (READ COMMITTED). Sem chave,
o índice parcial não vale e a linha sempre entra.
"""

from typing import Any

from sqlalchemy import Connection, Row, Table, select
from sqlalchemy.dialects.postgresql import insert

_SCOPE = ("tenant_id", "unit_id", "request_key")


def insert_once(
    connection: Connection, table: Table, row: dict[str, Any], request_key: str | None
) -> Row[Any] | None:
    """Grava `row` com a chave, se ela ainda não gravou nada na unidade.

    Returns:
        `None` se gravou; senão, a linha que a chave já tinha gravado, como está agora.
    """
    keyed = {**row, "request_key": request_key}
    written = connection.execute(
        insert(table)
        .values(keyed)
        .on_conflict_do_nothing(
            index_elements=list(_SCOPE), index_where=table.c.request_key.is_not(None)
        )
        .returning(table.c.id)
    )
    if written.first() is not None:
        return None
    return connection.execute(
        select(table).where(*(table.c[column] == keyed[column] for column in _SCOPE))
    ).one()
