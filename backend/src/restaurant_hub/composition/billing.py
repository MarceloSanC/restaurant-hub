"""A montagem de billing: a assinatura, a cobrança e o cadastro público."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from restaurant_hub.composition.common import Common, IdentityFacades, ModuleHttp
from restaurant_hub.features.billing.adapters.inbound.http import (
    dependencies,
    error_handlers,
    payment_router,
    router,
    signup_availability_router,
    signup_router,
)
from restaurant_hub.features.billing.adapters.inbound.http.payment_notice import NoticeAuthenticator
from restaurant_hub.features.billing.adapters.out.asaas.asaas_client import AsaasClient
from restaurant_hub.features.billing.adapters.out.asaas.asaas_payment_provider import (
    AsaasPaymentProvider,
)
from restaurant_hub.features.billing.adapters.out.identity.local_access_guard import (
    LocalAccessGuard,
)
from restaurant_hub.features.billing.adapters.out.identity.local_owner_accounts import (
    LocalOwnerAccounts,
)
from restaurant_hub.features.billing.adapters.out.identity.local_restaurant_directory import (
    LocalRestaurantDirectory,
)
from restaurant_hub.features.billing.adapters.out.postgres.charge_repository import (
    PostgresChargeRepository,
)
from restaurant_hub.features.billing.adapters.out.postgres.signup_repository import (
    PostgresSignupRepository,
)
from restaurant_hub.features.billing.adapters.out.postgres.subscription_repository import (
    PostgresSubscriptionRepository,
)
from restaurant_hub.features.billing.adapters.out.security.signup_link_issuer import (
    Sha256SignupLinkIssuer,
)
from restaurant_hub.features.billing.application.facade import (
    BillingReadFacade,
    BillingWriteAccessFacade,
)
from restaurant_hub.features.billing.application.ports.out.access_guard import AccessGuard
from restaurant_hub.features.billing.application.use_cases.confirm_signup import (
    ConfirmSignupUseCase,
)
from restaurant_hub.features.billing.application.use_cases.get_signup_availability import (
    GetSignupAvailabilityUseCase,
)
from restaurant_hub.features.billing.application.use_cases.get_subscription import (
    GetSubscriptionUseCase,
)
from restaurant_hub.features.billing.application.use_cases.handle_payment_notice import (
    HandlePaymentNoticeUseCase,
)
from restaurant_hub.features.billing.application.use_cases.issue_charge import IssueChargeUseCase
from restaurant_hub.features.billing.application.use_cases.list_subscriptions import (
    ListSubscriptionsUseCase,
)
from restaurant_hub.features.billing.application.use_cases.record_payment import (
    RecordPaymentUseCase,
)
from restaurant_hub.features.billing.application.use_cases.request_signup import (
    RequestSignupUseCase,
)
from restaurant_hub.features.billing.domain.exceptions.errors import SubscriptionReadOnlyError
from restaurant_hub.features.billing.domain.value_objects.money import Money
from restaurant_hub.features.billing.domain.value_objects.plan import Plan
from restaurant_hub.features.billing.domain.value_objects.signup_limits import (
    SIGNUP_WINDOW,
    SignupLimits,
)
from restaurant_hub.shared.infrastructure.http.write_gate import WriteGate


@dataclass
class BillingDependencies:
    """Os use cases de billing, o guard das rotas e a porta da escrita."""

    get_subscription: GetSubscriptionUseCase
    list_subscriptions: ListSubscriptionsUseCase
    record_payment: RecordPaymentUseCase
    # Anotado com o port, como o guard dos outros módulos.
    access_guard: AccessGuard
    # Stage 13.5 — cadastro público. Montado sempre; as rotas, só com `signup_enabled`.
    request_signup: RequestSignupUseCase
    confirm_signup: ConfirmSignupUseCase
    signup_enabled: bool
    # Issue #425 — montado sempre: diz se as duas de cima estão no ar.
    get_signup_availability: GetSignupAvailabilityUseCase
    # Stage 13.4: o ponto único que fecha a escrita do restaurante suspenso; `None` com o
    # bloqueio desligado na configuração (ADR 13.4.0001).
    write_gate: WriteGate | None
    # Stage 13.3 — a cobrança pelo provedor. As duas de baixo são `None` sem credencial, e a
    # rota do aviso então não existe.
    issue_charge: IssueChargeUseCase
    handle_payment_notice: HandlePaymentNoticeUseCase | None
    notice_authenticator: NoticeAuthenticator | None


@dataclass(frozen=True)
class BillingModule:
    """O contêiner das rotas e o que os outros módulos leem."""

    container: BillingDependencies
    write_access: BillingWriteAccessFacade


def wire_billing(common: Common, identity: IdentityFacades) -> BillingModule:
    """Monta billing. O plano é a configuração, conferida pelo domínio no boot."""
    cfg = common.settings
    subscriptions = PostgresSubscriptionRepository(common.engine)
    charges = PostgresChargeRepository(common.engine)
    signups = PostgresSignupRepository(common.engine)
    signup_links = Sha256SignupLinkIssuer()
    restaurants = LocalRestaurantDirectory(identity.restaurants)
    owner_accounts = LocalOwnerAccounts(identity.signup)
    plan = Plan(
        unit_price=Money(cfg.billing_unit_price) if cfg.billing_unit_price is not None else None,
        trial_days=cfg.billing_trial_days,
        overdue_grace_days=cfg.billing_overdue_grace_days,
        blocks_writes=cfg.billing_blocks_writes,
    )
    access_guard = LocalAccessGuard(
        access=identity.access, authenticate_request=identity.authenticate_request
    )
    # Sem a credencial do Asaas não há provedor. Só uma das duas variáveis é recusada no boot, em
    # `deployment_guard.py`.
    provider = (
        AsaasPaymentProvider(AsaasClient(cfg.asaas_api_key.get_secret_value()))
        if cfg.asaas_api_key is not None
        else None
    )
    # O restaurante é o do token, lido pelo guard das rotas, e quem responde se ele grava é
    # billing. Desligado, a porta não existe: nem a leitura da assinatura acontece.
    write_access = BillingWriteAccessFacade(BillingReadFacade(subscriptions, plan, common.clock))
    write_gate = (
        WriteGate(
            tenant_of=lambda request: identity.authenticate_request(request).tenant_id,
            accepts_writes=write_access.accepts_writes,
            confirm_account=identity.confirm_account,
            refusal=SubscriptionReadOnlyError,
        )
        if plan.blocks_writes
        else None
    )
    container = BillingDependencies(
        get_subscription=GetSubscriptionUseCase(
            subscriptions=subscriptions,
            restaurants=restaurants,
            plan=plan,
            clock=common.clock,
            guard=access_guard,
        ),
        list_subscriptions=ListSubscriptionsUseCase(
            subscriptions=subscriptions,
            restaurants=restaurants,
            plan=plan,
            clock=common.clock,
            guard=access_guard,
        ),
        record_payment=RecordPaymentUseCase(
            subscriptions=subscriptions,
            restaurants=restaurants,
            plan=plan,
            clock=common.clock,
            guard=access_guard,
        ),
        access_guard=access_guard,
        write_gate=write_gate,
        request_signup=RequestSignupUseCase(
            signups=signups,
            accounts=owner_accounts,
            link_issuer=signup_links,
            email_sender=common.email_sender,
            id_generator=common.id_generator,
            clock=common.clock,
            limits=SignupLimits(
                per_origin=cfg.signup_max_per_origin,
                per_email=cfg.signup_max_per_email,
                window=SIGNUP_WINDOW,
            ),
            # O mesmo prazo do convite de identity.
            link_ttl=timedelta(hours=cfg.invitation_token_ttl_hours),
            terms_version=cfg.signup_terms_version,
            base_url=cfg.app_base_url,
        ),
        confirm_signup=ConfirmSignupUseCase(
            signups=signups,
            accounts=owner_accounts,
            link_issuer=signup_links,
            plan=plan,
            clock=common.clock,
        ),
        signup_enabled=cfg.signup_enabled,
        get_signup_availability=GetSignupAvailabilityUseCase(
            enabled=cfg.signup_enabled, terms_version=cfg.signup_terms_version
        ),
        issue_charge=IssueChargeUseCase(
            subscriptions=subscriptions,
            restaurants=restaurants,
            plan=plan,
            clock=common.clock,
            guard=access_guard,
            charges=charges,
            id_generator=common.id_generator,
            provider=provider,
        ),
        handle_payment_notice=(
            HandlePaymentNoticeUseCase(
                charges=charges, provider=provider, plan=plan, clock=common.clock
            )
            if provider is not None
            else None
        ),
        notice_authenticator=(
            NoticeAuthenticator(cfg.asaas_webhook_token.get_secret_value())
            if cfg.asaas_webhook_token is not None
            else None
        ),
    )
    return BillingModule(container=container, write_access=write_access)


def wire_billing_http(deps: BillingDependencies) -> tuple[ModuleHttp, ModuleHttp]:
    """As rotas de billing, em dois blocos: a assinatura, e o cadastro com a cobrança.

    São blocos porque a ordem das rotas é a do OpenAPI publicado, e entre eles há rotas de outros
    módulos. Desligado, o cadastro público não tem rota; sem credencial, nem o aviso do provedor.
    """
    subscription = ModuleHttp(
        routers=(router.router,),
        dependency_overrides={
            dependencies.get_access_guard: lambda: deps.access_guard,
            router._get_get_subscription: lambda: deps.get_subscription,
            router._get_list_subscriptions: lambda: deps.list_subscriptions,
            router._get_record_payment: lambda: deps.record_payment,
        },
        register_error_handlers=(error_handlers.register_billing_error_handlers,),
    )
    routers = [signup_availability_router.router]
    overrides: dict[Callable[..., Any], Callable[..., Any]] = {
        signup_availability_router._get_get_signup_availability: (
            lambda: deps.get_signup_availability
        ),
        payment_router._get_issue_charge: lambda: deps.issue_charge,
    }
    if deps.signup_enabled:
        routers.append(signup_router.router)
        overrides |= {
            signup_router._get_request_signup: lambda: deps.request_signup,
            signup_router._get_confirm_signup: lambda: deps.confirm_signup,
        }
    routers.append(payment_router.router)
    if deps.handle_payment_notice is not None:
        routers.append(payment_router.notice_router)
        overrides |= {
            payment_router._get_handle_payment_notice: lambda: deps.handle_payment_notice,
            payment_router.get_notice_authenticator: lambda: deps.notice_authenticator,
        }
    return subscription, ModuleHttp(routers=tuple(routers), dependency_overrides=overrides)
