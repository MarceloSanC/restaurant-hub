"""Se o cadastro público está aberto (issue #425).

**Montado sempre**, ao contrário de `signup_router.py`, que não existe com `SIGNUP_ENABLED`
desligado: é por aqui que a tela sabe se mostra o cadastro. Sem credencial, e responde só a
configuração.
"""

from typing import Annotated

from fastapi import APIRouter, Depends

from restaurant_hub.features.billing.adapters.inbound.http.signup_schemas import (
    SignupAvailabilityResponse,
)
from restaurant_hub.features.billing.application.use_cases.get_signup_availability import (
    GetSignupAvailabilityUseCase,
)

router = APIRouter(tags=["signup"])


def _get_get_signup_availability() -> GetSignupAvailabilityUseCase:
    raise RuntimeError(
        "dependência 'billing_get_signup_availability' não foi conectada pelo composition root — "
        "veja wire_dependencies() e create_app()"
    )


@router.get("/signups/availability", response_model=SignupAvailabilityResponse)
def get_signup_availability(
    use_case: Annotated[GetSignupAvailabilityUseCase, Depends(_get_get_signup_availability)],
) -> SignupAvailabilityResponse:
    """Se o cadastro público está aberto, e a versão dos termos que ele aceita. Sem login."""
    result = use_case.execute()
    return SignupAvailabilityResponse(is_open=result.is_open, terms_version=result.terms_version)
