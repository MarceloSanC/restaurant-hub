"""Quando o dia de venda acaba, no relógio da unidade."""

from datetime import UTC, date, datetime, time, timedelta, tzinfo
from typing import Final

# O dia do PDV é o do caixa, e a venda da madrugada é do dia em que o turno abriu. O corte é o
# padrão do dia operacional da escala (ADR 4.1.0002): nele, nenhum turno da véspera está aberto.
_DAY_CUTOFF: Final = time(5, 0)


def sales_day_end(day: date, zone: tzinfo) -> datetime:
    """O corte do dia seguinte, em UTC: contagem a partir daqui já viu o consumo do dia."""
    return datetime.combine(day + timedelta(days=1), _DAY_CUTOFF, tzinfo=zone).astimezone(UTC)
