"""O que a documentação pública do Asaas **não** afirma, num lugar só (Stage 13.3).

Cada função é uma leitura nossa, com o item de `docs/domain/billing/subscription.md` §7 que a
confirma na conta de testes. Se a conta a desmentir, muda-se aqui; o resto do adapter só usa o que
a documentação diz (https://docs.asaas.com, lida em 2026-12-28).
"""

import logging
from collections.abc import Mapping
from datetime import date
from typing import Any, Final
from urllib.parse import urlsplit

from restaurant_hub.features.billing.application.ports.out.payment_provider import ChargeStatus

_log = logging.getLogger(__name__)

# A referência da API lista os status sem definir cada um; o sentido vem dos eventos homônimos.
_STATUS: Final[Mapping[str, ChargeStatus]] = {
    "PENDING": ChargeStatus.OPEN,
    "AWAITING_RISK_ANALYSIS": ChargeStatus.OPEN,
    "OVERDUE": ChargeStatus.OVERDUE,
    "DUNNING_REQUESTED": ChargeStatus.OVERDUE,
    "CONFIRMED": ChargeStatus.PAID,
    "RECEIVED": ChargeStatus.PAID,
    "RECEIVED_IN_CASH": ChargeStatus.PAID,
    "DUNNING_RECEIVED": ChargeStatus.PAID,
    "REFUND_REQUESTED": ChargeStatus.REFUNDED,
    "REFUND_IN_PROGRESS": ChargeStatus.REFUNDED,
    "REFUNDED": ChargeStatus.REFUNDED,
    "CHARGEBACK_REQUESTED": ChargeStatus.REFUNDED,
    "CHARGEBACK_DISPUTE": ChargeStatus.REFUNDED,
    "AWAITING_CHARGEBACK_REVERSAL": ChargeStatus.REFUNDED,
}
_PAGE_DOMAIN: Final = "asaas.com"
_PAID_ON_FIELDS: Final = ("clientPaymentDate", "confirmedDate", "paymentDate")


def charge_status(payment: Mapping[str, Any]) -> ChargeStatus:
    """**P2** — o status da cobrança. O que não conhecemos **não** é pago: conta como em aberto."""
    if payment.get("deleted") is True:
        return ChargeStatus.CANCELLED
    status = _STATUS.get(str(payment.get("status")))
    if status is None:
        _log.warning("o Asaas devolveu uma cobrança com status desconhecido")
        return ChargeStatus.OPEN
    return status


def paid_on(payment: Mapping[str, Any]) -> date | None:
    """**P3** — o dia em que o cliente pagou, do campo mais próximo dele ao mais distante.

    `confirmedDate` aparece no exemplo do aviso, mas não na referência da API. `paymentDate` é a
    data da liquidação, que no cartão vem um mês depois.
    """
    for name in _PAID_ON_FIELDS:
        value = payment.get(name)
        if isinstance(value, str):
            try:
                return date.fromisoformat(value)
            except ValueError:
                continue
    return None


def payment_page(payment: Mapping[str, Any]) -> str | None:
    """**P4** — a `invoiceUrl`, se for mesmo do Asaas: a tela manda o dono para ela.

    Os exemplos são todos `https://www.asaas.com/i/...`; o endereço no ambiente de testes não é
    documentado, e se supõe que seja do mesmo domínio.
    """
    url = payment.get("invoiceUrl")
    if not isinstance(url, str) or not url.isprintable():
        return None
    try:
        address = urlsplit(url)
        host = address.hostname or ""
    except ValueError:
        return None
    ours = host == _PAGE_DOMAIN or host.endswith(f".{_PAGE_DOMAIN}")
    return url if address.scheme == "https" and ours and "@" not in address.netloc else None
