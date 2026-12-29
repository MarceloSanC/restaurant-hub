"""O dia da unidade: do calendário, no relógio dela (ADR 12.2.0001)."""

from datetime import UTC, date, datetime, time, timedelta, tzinfo


def day_of(instant: datetime, zone: tzinfo) -> date:
    """O dia da unidade em que o instante cai."""
    return instant.astimezone(zone).date()


def day_bounds(day: date, zone: tzinfo) -> tuple[datetime, datetime]:
    """O começo do dia e o do dia seguinte, em UTC; o fim fica de fora.

    Na virada do horário de verão o dia tem 23 ou 25 horas, e é por isso que o fim é a
    meia-noite seguinte, e não o começo mais 24 horas.

    Raises:
        OverflowError: dia na ponta do calendário, sem instante que o represente.
    """
    start = datetime.combine(day, time.min, tzinfo=zone)
    end = datetime.combine(day + timedelta(days=1), time.min, tzinfo=zone)
    return start.astimezone(UTC), end.astimezone(UTC)
