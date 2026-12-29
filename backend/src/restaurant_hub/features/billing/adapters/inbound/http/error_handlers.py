"""Mapa exceção → status HTTP do BC billing.

Um handler só, registrado sobre as **duas** raízes do BC (ADR 3.9.0001 §4);
`tests/unit/test_status_map.py` cobra o registro e a totalidade do mapa. As faixas são as dos
outros BCs: 404 para o recurso do path, 409 para conflito com estado gravado, 422 para conteúdo
inválido, 503 para o provedor de pagamento que não respondeu (Stage 13.3).

**401 e o 403 de permissão são de identity**, com corpo constante (L-BG1). O 403 daqui é o do
restaurante que só consulta, e traz `code` porque a tela precisa distingui-lo (ADR 13.4.0001); o do
aviso de pagamento não é de conta nenhuma e nasce em `payment_notice.py` (ADR 13.3.0002).

`InvalidPlanError` não nasce de pedido nenhum: ela impede o boot. Tem entrada porque o mapa é
total.

O corpo é `{"detail", "type": "billing_error", "code", ...}`; `code` é o nome da classe em
snake_case sem `Error`. O período fora de vez traz `expected_period_starts_on`.
"""

import re
from typing import Final

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from restaurant_hub.features.billing.application.errors import (
    BillingApplicationError,
    ChargeInProgressError,
    ChargeRefusedError,
    InvalidPayerError,
    InvalidSignupLinkError,
    MonthlyAmountNotDefinedError,
    OnlinePaymentNotConfiguredError,
    PaymentProviderUnavailableError,
    RestaurantNotFoundError,
    TermsVersionOutdatedError,
    TooManySignupsError,
)
from restaurant_hub.features.billing.domain.exceptions.errors import (
    BillingError,
    InvalidIdentifierError,
    InvalidMoneyError,
    InvalidPlanError,
    InvalidReceiptError,
    InvalidSignupError,
    InvalidSubscriptionError,
    NotTheNextPeriodError,
    PeriodAlreadyPaidError,
    SubscriptionReadOnlyError,
)

type BillingFailure = BillingError | BillingApplicationError

HTTP_FORBIDDEN: Final = 403
HTTP_NOT_FOUND: Final = 404
HTTP_CONFLICT: Final = 409
HTTP_UNPROCESSABLE: Final = 422
HTTP_TOO_MANY_REQUESTS: Final = 429
HTTP_UNAVAILABLE: Final = 503

BILLING_ERROR_TYPE: Final = "billing_error"

BILLING_ERROR_STATUS: Final[dict[type[BillingFailure], int]] = {
    RestaurantNotFoundError: HTTP_NOT_FOUND,
    SubscriptionReadOnlyError: HTTP_FORBIDDEN,
    PeriodAlreadyPaidError: HTTP_CONFLICT,
    NotTheNextPeriodError: HTTP_CONFLICT,
    InvalidIdentifierError: HTTP_UNPROCESSABLE,
    InvalidMoneyError: HTTP_UNPROCESSABLE,
    InvalidPlanError: HTTP_UNPROCESSABLE,
    InvalidReceiptError: HTTP_UNPROCESSABLE,
    InvalidSubscriptionError: HTTP_UNPROCESSABLE,
    # Stage 13.5 — cadastro público (ADR 13.5.0002). O link inválido é 422, e não 401: ele não é
    # credencial de sessão, e 401 é de identity.
    InvalidSignupError: HTTP_UNPROCESSABLE,
    InvalidSignupLinkError: HTTP_UNPROCESSABLE,
    TermsVersionOutdatedError: HTTP_CONFLICT,
    TooManySignupsError: HTTP_TOO_MANY_REQUESTS,
    # Stage 13.3 — cobrança pelo provedor.
    OnlinePaymentNotConfiguredError: HTTP_CONFLICT,
    MonthlyAmountNotDefinedError: HTTP_CONFLICT,
    ChargeInProgressError: HTTP_CONFLICT,
    InvalidPayerError: HTTP_UNPROCESSABLE,
    ChargeRefusedError: HTTP_UNPROCESSABLE,
    PaymentProviderUnavailableError: HTTP_UNAVAILABLE,
}

_CAMEL_BOUNDARY: Final = re.compile(r"(?<!^)(?=[A-Z])")


def resolve_status(exc: BillingFailure) -> int:
    """Status da exceção, pelo `__mro__` (a totalidade continua exigindo entrada própria)."""
    for exc_type in type(exc).__mro__:
        status = BILLING_ERROR_STATUS.get(exc_type)
        if status is not None:
            return status
    return HTTP_UNPROCESSABLE


def error_code(exc: BaseException) -> str:
    """O `code` do corpo: o nome da classe em snake_case, sem o sufixo `Error`."""
    return _CAMEL_BOUNDARY.sub("_", type(exc).__name__.removesuffix("Error")).lower()


def build_error_response(exc: BillingFailure) -> JSONResponse:
    """A resposta do erro de billing: status do mapa, discriminador, `code` e estado."""
    content: dict[str, object] = {
        "detail": str(exc),
        "type": BILLING_ERROR_TYPE,
        "code": error_code(exc),
    }
    if isinstance(exc, NotTheNextPeriodError):
        content["expected_period_starts_on"] = exc.expected.isoformat()
    return JSONResponse(status_code=resolve_status(exc), content=content)


def register_billing_error_handlers(app: FastAPI) -> None:
    """Registra o handler único do BC sobre as **duas** raízes (ADR 3.9.0001 §4)."""

    @app.exception_handler(BillingApplicationError)
    @app.exception_handler(BillingError)
    async def billing_error_handler(request: Request, exc: BillingFailure) -> JSONResponse:
        return build_error_response(exc)
