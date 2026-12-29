"""O período dos painéis: dias inteiros, com as duas pontas."""

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Final

from restaurant_hub.features.hub.domain.exceptions.errors import InvalidHubPeriodError

# Os limites do ponto, que o hub lê: um mês com as pontas das semanas. Um teste trava a igualdade.
MAX_DAYS: Final = 42
FIRST_YEAR: Final = 2000
LAST_YEAR: Final = 2100


@dataclass(frozen=True)
class HubPeriod:
    """De `first_day` a `last_day`, inclusive.

    Raises:
        InvalidHubPeriodError: invertido, maior que `MAX_DAYS` dias ou fora dos anos aceitos.
    """

    first_day: date
    last_day: date

    def __post_init__(self) -> None:
        if self.first_day > self.last_day:
            raise InvalidHubPeriodError("o primeiro dia vem depois do último")
        if len(self.days) > MAX_DAYS:
            raise InvalidHubPeriodError(f"o período vai até {MAX_DAYS} dias")
        if self.first_day.year < FIRST_YEAR or self.last_day.year > LAST_YEAR:
            raise InvalidHubPeriodError(f"o ano vai de {FIRST_YEAR} a {LAST_YEAR}")

    @property
    def days(self) -> tuple[date, ...]:
        """Os dias, em ordem."""
        count = (self.last_day - self.first_day).days + 1
        return tuple(self.first_day + timedelta(n) for n in range(count))
