"""Rotas da cobrança pelo provedor (Stage 13.3): o dono pede, o provedor avisa.

São dois routers, porque só um existe sempre:

- `router` — `POST /subscription/charges`, do dono. Sem provedor configurado responde 409
  `online_payment_not_configured`, e o contrato da API não depende da configuração.
- `notice_router` — `POST /webhooks/asaas`, do provedor. O composition root só o registra com a
  credencial configurada: sem ela a rota não existe (404).

O aviso responde **200 sempre que foi recebido**, tenha mudado algo ou não: o Asaas trata qualquer
outro status como falha e, depois de 15 seguidas, para de avisar. Só o que vale repetir (o provedor
não respondeu à conferência) sai como erro, e aí é o reenvio dele que resolve.
"""

from typing import Annotated, Never

from fastapi import APIRouter, Depends, Request

from restaurant_hub.features.billing.adapters.inbound.http.dependencies import (
    BillingAccessGuard,
    CurrentActor,
)
from restaurant_hub.features.billing.adapters.inbound.http.payment_notice import (
    NoticeAuthenticator,
    read_notice,
)
from restaurant_hub.features.billing.adapters.inbound.http.payment_schemas import (
    ChargeResponse,
    IssueChargeRequest,
    PaymentNoticeResponse,
)
from restaurant_hub.features.billing.application.dtos.commands import (
    HandlePaymentNoticeCommand,
    IssueChargeCommand,
)
from restaurant_hub.features.billing.application.ports.out.access_guard import (
    PERMISSION_MANAGE_TENANT,
)
from restaurant_hub.features.billing.application.use_cases.handle_payment_notice import (
    HandlePaymentNoticeUseCase,
)
from restaurant_hub.features.billing.application.use_cases.issue_charge import (
    IssueChargeUseCase,
)

router = APIRouter(tags=["billing"])
notice_router = APIRouter(tags=["billing"])


def _not_wired(name: str) -> Never:
    raise RuntimeError(
        f"dependência {name!r} não foi conectada pelo composition root — "
        "veja wire_dependencies() e create_app()"
    )


def _get_issue_charge() -> IssueChargeUseCase:
    _not_wired("billing_issue_charge")


def _get_handle_payment_notice() -> HandlePaymentNoticeUseCase:
    _not_wired("billing_handle_payment_notice")


def get_notice_authenticator() -> NoticeAuthenticator:
    """Chave do `dependency_overrides`, preenchida pelo composition root."""
    _not_wired("billing_notice_authenticator")


async def _notified_charge(
    request: Request,
    authenticator: Annotated[NoticeAuthenticator, Depends(get_notice_authenticator)],
) -> str | None:
    """Assíncrona porque lê o corpo; a rota é síncrona porque fala com o banco e o provedor."""
    return await read_notice(request, authenticator)


@router.post("/subscription/charges", response_model=ChargeResponse)
def issue_charge(
    payload: IssueChargeRequest,
    actor: CurrentActor,
    guard: BillingAccessGuard,
    use_case: Annotated[IssueChargeUseCase, Depends(_get_issue_charge)],
) -> ChargeResponse:
    """A cobrança do próximo período; repetir o pedido devolve a mesma, por isso 200 e não 201."""
    scope = guard.authorize_tenant(actor, PERMISSION_MANAGE_TENANT)
    result = use_case.execute(
        IssueChargeCommand(
            actor=actor,
            tenant_id=scope.tenant_id,
            method=payload.method,
            payer_name=payload.payer.name,
            payer_tax_id=payload.payer.tax_id,
            payer_email=payload.payer.email,
        )
    )
    return ChargeResponse.from_result(result)


@notice_router.post("/webhooks/asaas", response_model=PaymentNoticeResponse)
def receive_payment_notice(
    reference: Annotated[str | None, Depends(_notified_charge)],
    use_case: Annotated[HandlePaymentNoticeUseCase, Depends(_get_handle_payment_notice)],
) -> PaymentNoticeResponse:
    """O aviso do Asaas. A resposta não diz se a cobrança existe nem o que mudou."""
    if reference is not None:
        use_case.execute(HandlePaymentNoticeCommand(provider_reference=reference))
    return PaymentNoticeResponse(received=True)
