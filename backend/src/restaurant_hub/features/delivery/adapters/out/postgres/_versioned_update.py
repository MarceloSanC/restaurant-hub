"""A gravação condicional à versão anterior, comum aos dois repositórios (L-CO2, L-DE2).

Uma instrução só: de duas gravações sobre a mesma versão, a segunda espera o lock da primeira,
relê o predicado (READ COMMITTED) e não casa mais. A versão atual é lida depois da recusa, para
separar "não existe" de "mudou".
"""

from dataclasses import dataclass
from typing import Any

from sqlalchemy import Engine, Table, select

_ADDRESS = ("tenant_id", "unit_id", "id")


@dataclass(frozen=True)
class Refused:
    """A gravação não aconteceu; `current` é a versão gravada, `None` se o registro não existe.

    Um tipo, e não só o número: quem venceu a corrida pode ter gravado a **mesma** versão que o
    perdedor pretendia, e o número sozinho não diz quem gravou.
    """

    current: int | None


def write_over_previous_version(
    engine: Engine, table: Table, row: dict[str, Any]
) -> Refused | None:
    """Grava `row` sobre a versão `row["version"] - 1`, com o endereço só no `WHERE`.

    Returns:
        `None` se gravou; senão, a recusa.
    """
    address = [table.c[column] == row[column] for column in _ADDRESS]
    values = {column: value for column, value in row.items() if column not in _ADDRESS}
    with engine.begin() as connection:
        written = connection.execute(
            table.update().where(*address, table.c.version == row["version"] - 1).values(values)
        )
        if written.rowcount == 1:
            return None
        current = connection.execute(select(table.c.version).where(*address)).scalar_one_or_none()
    return Refused(None if current is None else int(current))
