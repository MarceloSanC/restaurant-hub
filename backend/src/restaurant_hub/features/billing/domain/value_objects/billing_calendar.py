"""O calendário da cobrança: dias inteiros, no fuso da plataforma, e períodos de um mês.

Vencimento é um **dia**, não um instante: é assim que boleto, Pix e cartão são cobrados. O dia
é o de Brasília para todo restaurante, porque quem cobra é a plataforma; o fuso da unidade é da
escala, não daqui.
"""

import calendar
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Final
from zoneinfo import ZoneInfo

from restaurant_hub.features.billing.domain.exceptions.errors import InvalidSubscriptionError

BILLING_TIMEZONE: Final = "America/Sao_Paulo"


def billing_date(instant: datetime) -> date:
    """O dia da cobrança em que `instant` cai.

    Raises:
        InvalidSubscriptionError: instante sem fuso.
    """
    if instant.tzinfo is None:
        raise InvalidSubscriptionError("o instante precisa de fuso")
    return instant.astimezone(ZoneInfo(BILLING_TIMEZONE)).date()


@dataclass(frozen=True)
class BillingPeriod:
    """O período que um pagamento cobre, com os dois dias incluídos."""

    starts_on: date
    ends_on: date

    def __post_init__(self) -> None:
        if self.ends_on < self.starts_on:
            raise InvalidSubscriptionError("o período termina antes de começar")

    @classmethod
    def month_from(cls, starts_on: date, billing_day: int) -> "BillingPeriod":
        """Um mês a partir de `starts_on`, até a véspera do `billing_day` do mês seguinte.

        No mês que não tem o dia, vale o último dele. Guardar o `billing_day` à parte é o que
        faz 31 de janeiro → 28 de fevereiro → 31 de março: contar um mês a partir do dia 28
        prenderia a assinatura no dia 28 para sempre.
        """
        year, month = starts_on.year, starts_on.month + 1
        if month > calendar.DECEMBER:
            year, month = year + 1, calendar.JANUARY
        last_day = calendar.monthrange(year, month)[1]
        following = date(year, month, min(billing_day, last_day))
        return cls(starts_on, following - timedelta(days=1))
