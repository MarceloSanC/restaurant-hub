"""Rotas públicas do cadastro (Stage 13.5, ADRs 13.5.0001 e 13.5.0002).

**Sem credencial, de propósito**: quem se cadastra ainda não tem conta. A primeira é protegida pelo
limite de tentativas; a segunda, pelo link do e-mail.

**Router próprio porque ele pode não existir**: com `SIGNUP_ENABLED` desligado o composition root
não o monta, e a resposta é a de uma rota que não existe. `availability_router` existe sempre: é por
ele que a tela sabe se o cadastro está aberto (issue #425).
"""

import ipaddress
from typing import Annotated, Final, Never

from fastapi import APIRouter, Depends, Request, Response, status

from restaurant_hub.features.billing.adapters.inbound.http.signup_schemas import (
    ConfirmSignupRequest,
    ConfirmSignupResponse,
    SignupAvailabilityResponse,
    SignupRequest,
)
from restaurant_hub.features.billing.application.dtos.commands import (
    ConfirmSignupCommand,
    RequestSignupCommand,
)
from restaurant_hub.features.billing.application.use_cases.confirm_signup import (
    ConfirmSignupUseCase,
)
from restaurant_hub.features.billing.application.use_cases.get_signup_availability import (
    GetSignupAvailabilityUseCase,
)
from restaurant_hub.features.billing.application.use_cases.request_signup import (
    RequestSignupUseCase,
)

router = APIRouter(tags=["signup"])
availability_router = APIRouter(tags=["signup"])

# Todos os pedidos sem endereço dividem uma contagem só: na dúvida, o limite aperta.
_UNKNOWN_ORIGIN: Final = "unknown"
# Quem tem um endereço IPv6 costuma ter a rede /64 inteira, e trocaria de endereço a cada pedido.
_IPV6_PREFIX: Final = 64


def _not_wired(name: str) -> Never:
    raise RuntimeError(
        f"dependência {name!r} não foi conectada pelo composition root — "
        "veja wire_dependencies() e create_app()"
    )


def _get_request_signup() -> RequestSignupUseCase:
    _not_wired("billing_request_signup")


def _get_confirm_signup() -> ConfirmSignupUseCase:
    _not_wired("billing_confirm_signup")


def _get_get_signup_availability() -> GetSignupAvailabilityUseCase:
    _not_wired("billing_get_signup_availability")


def request_origin(request: Request) -> str:
    """De onde veio o pedido, para o limite de tentativas.

    É o endereço que o **servidor** informa, nunca um cabeçalho lido aqui: `X-Forwarded-For` é
    escrito por quem pede, e só o servidor sabe se o proxy que o repassou é o nosso
    (`FORWARDED_ALLOW_IPS` do uvicorn).
    """
    if request.client is None:
        return _UNKNOWN_ORIGIN
    try:
        address = ipaddress.ip_address(request.client.host)
    except ValueError:
        return _UNKNOWN_ORIGIN
    if isinstance(address, ipaddress.IPv4Address):
        return str(address)
    if address.ipv4_mapped is not None:
        return str(address.ipv4_mapped)
    return str(ipaddress.ip_network((int(address), _IPV6_PREFIX), strict=False))


@availability_router.get("/signups/availability", response_model=SignupAvailabilityResponse)
def get_signup_availability(
    use_case: Annotated[GetSignupAvailabilityUseCase, Depends(_get_get_signup_availability)],
) -> SignupAvailabilityResponse:
    """Se o cadastro público está aberto, e a versão dos termos que ele aceita. Sem login."""
    result = use_case.execute()
    return SignupAvailabilityResponse(is_open=result.is_open, terms_version=result.terms_version)


@router.post("/signups", status_code=status.HTTP_202_ACCEPTED)
def request_signup(
    payload: SignupRequest,
    origin: Annotated[str, Depends(request_origin)],
    use_case: Annotated[RequestSignupUseCase, Depends(_get_request_signup)],
) -> Response:
    """Pede o cadastro. **202 com corpo vazio, haja conta com o e-mail ou não.**

    O que aconteceu vai no e-mail. 409 se os termos aceitos não são os atuais; 422 se um dado é
    inválido; 429 acima do limite de tentativas.
    """
    use_case.execute(
        RequestSignupCommand(
            restaurant_name=payload.restaurant_name,
            owner_name=payload.owner_name,
            owner_email=payload.email,
            accepted_terms_version=payload.accepted_terms_version,
            origin=origin,
        )
    )
    return Response(status_code=status.HTTP_202_ACCEPTED)


@router.post(
    "/signups/confirmations",
    status_code=status.HTTP_201_CREATED,
    response_model=ConfirmSignupResponse,
)
def confirm_signup(
    payload: ConfirmSignupRequest,
    use_case: Annotated[ConfirmSignupUseCase, Depends(_get_confirm_signup)],
) -> ConfirmSignupResponse:
    """Confirma o e-mail e cria o restaurante; devolve o link em que o dono define a senha.

    422 com um corpo só para link desconhecido, vencido ou já usado.
    """
    result = use_case.execute(ConfirmSignupCommand(token=payload.token.get_secret_value()))
    return ConfirmSignupResponse(setup_link=result.setup_link)
