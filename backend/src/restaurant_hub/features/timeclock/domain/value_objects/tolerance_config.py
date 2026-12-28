"""Value object ToleranceConfig — quanto atraso e saída antecipada ainda são pontuais."""

from dataclasses import dataclass

from restaurant_hub.features.timeclock.domain.exceptions.errors import (
    InvalidToleranceConfigError,
)

_MAX_MINUTES = 120


@dataclass(frozen=True)
class ToleranceConfig:
    """Tolerâncias do restaurante, em minutos inteiros de 0 a 120.

    Attributes:
        late_minutes: atraso tolerado; só conta como atraso o que for **maior**.
        early_leave_minutes: saída antecipada tolerada, idem.
    """

    late_minutes: int
    early_leave_minutes: int

    def __post_init__(self) -> None:
        for value in (self.late_minutes, self.early_leave_minutes):
            # `type is int`, não `isinstance`: `bool` é `int` e passaria como 0/1 minuto.
            if type(value) is not int or not 0 <= value <= _MAX_MINUTES:
                raise InvalidToleranceConfigError(
                    f"deve ser um número inteiro de 0 a {_MAX_MINUTES} minutos"
                )

    @classmethod
    def default(cls) -> "ToleranceConfig":
        """5 e 5 — o **único** sítio do default (CLT art. 58, § 1º; `attendance.md` §5.3)."""
        return cls(late_minutes=5, early_leave_minutes=5)
