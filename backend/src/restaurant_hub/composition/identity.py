"""A montagem de identity, o primeiro dos módulos: os outros recebem as fachadas daqui.

As fachadas usam os **mesmos** repositórios, `EmailSender` e `Clock` das rotas de identity: um
grafo, um `Engine` (ADR 3.5.0001).
"""

from dataclasses import dataclass
from datetime import timedelta

from fastapi import Request
from sqlalchemy import Engine

from restaurant_hub.composition.common import Common, IdentityFacades, ModuleHttp
from restaurant_hub.features.identity.adapters.inbound.http import (
    dependencies,
    error_handlers,
    router,
)
from restaurant_hub.features.identity.adapters.out.postgres.module_settings_repository import (
    PostgresModuleSettingsRepository,
)
from restaurant_hub.features.identity.adapters.out.postgres.password_setup_token_repository import (
    PostgresPasswordSetupTokenRepository,
)
from restaurant_hub.features.identity.adapters.out.postgres.restaurant_repository import (
    PostgresRestaurantRepository,
)
from restaurant_hub.features.identity.adapters.out.postgres.session_repository import (
    PostgresSessionRepository,
)
from restaurant_hub.features.identity.adapters.out.postgres.unit_of_work import PostgresUnitOfWork
from restaurant_hub.features.identity.adapters.out.postgres.unit_repository import (
    PostgresUnitRepository,
)
from restaurant_hub.features.identity.adapters.out.postgres.user_repository import (
    PostgresUserRepository,
)
from restaurant_hub.features.identity.adapters.out.security.argon2_hasher import (
    Argon2PasswordHasher,
)
from restaurant_hub.features.identity.adapters.out.security.jwt_issuer import JwtTokenIssuer
from restaurant_hub.features.identity.adapters.out.security.setup_token_issuer import (
    Sha256SetupTokenIssuer,
)
from restaurant_hub.features.identity.application.facade import (
    IdentityAccessFacade,
    IdentityAccountNameFacade,
    IdentityAudienceFacade,
    IdentityFacade,
    IdentityModuleFacade,
    IdentityRestaurantFacade,
    IdentitySignupFacade,
    IdentitySystemActorFacade,
    IdentityUnitFacade,
    IdentityVisibleUnitsFacade,
)
from restaurant_hub.features.identity.application.use_cases._attempt_limit import (
    AttemptGate,
    AttemptLimits,
)
from restaurant_hub.features.identity.application.use_cases.authenticate_user import (
    AuthenticateUserUseCase,
)
from restaurant_hub.features.identity.application.use_cases.authorize_action import (
    AuthorizeActionUseCase,
)
from restaurant_hub.features.identity.application.use_cases.change_account_status import (
    ChangeAccountStatusUseCase,
)
from restaurant_hub.features.identity.application.use_cases.change_my_name import (
    ChangeMyNameUseCase,
)
from restaurant_hub.features.identity.application.use_cases.check_email_registered import (
    CheckEmailRegisteredUseCase,
)
from restaurant_hub.features.identity.application.use_cases.correct_owner_email import (
    CorrectOwnerEmailUseCase,
)
from restaurant_hub.features.identity.application.use_cases.create_unit import CreateUnitUseCase
from restaurant_hub.features.identity.application.use_cases.create_user import CreateUserUseCase
from restaurant_hub.features.identity.application.use_cases.find_account_by_email import (
    FindAccountByEmailUseCase,
)
from restaurant_hub.features.identity.application.use_cases.get_account_role import (
    GetAccountRoleUseCase,
)
from restaurant_hub.features.identity.application.use_cases.get_login_emails import (
    GetLoginEmailsUseCase,
)
from restaurant_hub.features.identity.application.use_cases.get_module_settings import (
    GetModuleSettingsUseCase,
)
from restaurant_hub.features.identity.application.use_cases.get_my_account import (
    GetMyAccountUseCase,
)
from restaurant_hub.features.identity.application.use_cases.get_unit_timezone import (
    GetUnitTimezoneUseCase,
)
from restaurant_hub.features.identity.application.use_cases.invite_owner import InviteOwnerUseCase
from restaurant_hub.features.identity.application.use_cases.invite_user import InviteUserUseCase
from restaurant_hub.features.identity.application.use_cases.issue_system_actor import (
    IssueSystemActorUseCase,
)
from restaurant_hub.features.identity.application.use_cases.list_platform_restaurants import (
    ListPlatformRestaurantsUseCase,
)
from restaurant_hub.features.identity.application.use_cases.list_users import ListUsersUseCase
from restaurant_hub.features.identity.application.use_cases.open_restaurant import (
    OpenRestaurantUseCase,
)
from restaurant_hub.features.identity.application.use_cases.provision_account import (
    ProvisionAccountUseCase,
)
from restaurant_hub.features.identity.application.use_cases.provision_restaurant import (
    ProvisionRestaurantUseCase,
)
from restaurant_hub.features.identity.application.use_cases.read_account_names import (
    ReadAccountNamesUseCase,
)
from restaurant_hub.features.identity.application.use_cases.read_module_settings import (
    ReadModuleSettingsUseCase,
)
from restaurant_hub.features.identity.application.use_cases.read_restaurant_directory import (
    ReadRestaurantDirectoryUseCase,
)
from restaurant_hub.features.identity.application.use_cases.read_unit_audience import (
    ReadUnitAudienceUseCase,
)
from restaurant_hub.features.identity.application.use_cases.refresh_session import (
    RefreshSessionUseCase,
)
from restaurant_hub.features.identity.application.use_cases.reissue_setup_link import (
    ReissueSetupLinkUseCase,
)
from restaurant_hub.features.identity.application.use_cases.request_password_reset import (
    RequestPasswordResetUseCase,
)
from restaurant_hub.features.identity.application.use_cases.revoke_all_sessions import (
    RevokeAllSessionsUseCase,
)
from restaurant_hub.features.identity.application.use_cases.revoke_session import (
    RevokeSessionUseCase,
)
from restaurant_hub.features.identity.application.use_cases.send_invitation import (
    SendInvitationUseCase,
)
from restaurant_hub.features.identity.application.use_cases.set_password_with_token import (
    SetPasswordWithTokenUseCase,
)
from restaurant_hub.features.identity.application.use_cases.start_impersonation import (
    StartImpersonationUseCase,
)
from restaurant_hub.features.identity.application.use_cases.update_module_settings import (
    UpdateModuleSettingsUseCase,
)
from restaurant_hub.features.identity.application.use_cases.update_unit import UpdateUnitUseCase
from restaurant_hub.features.identity.application.use_cases.update_user_access import (
    UpdateUserAccessUseCase,
)
from restaurant_hub.features.identity.domain.value_objects.permission import Permission
from restaurant_hub.shared.infrastructure.limits.in_memory_request_limiter import (
    InMemoryRequestLimiter,
)


@dataclass
class IdentityDependencies:
    """Os use cases e o guard das rotas de identity."""

    authenticate_user: AuthenticateUserUseCase
    refresh_session: RefreshSessionUseCase
    revoke_session: RevokeSessionUseCase
    provision_restaurant: ProvisionRestaurantUseCase
    create_unit: CreateUnitUseCase
    update_unit: UpdateUnitUseCase
    get_my_account: GetMyAccountUseCase
    change_my_name: ChangeMyNameUseCase
    start_impersonation: StartImpersonationUseCase
    list_platform_restaurants: ListPlatformRestaurantsUseCase
    create_user: CreateUserUseCase
    list_users: ListUsersUseCase
    update_user_access: UpdateUserAccessUseCase
    change_account_status: ChangeAccountStatusUseCase
    invite_user: InviteUserUseCase
    invite_owner: InviteOwnerUseCase
    correct_owner_email: CorrectOwnerEmailUseCase
    reissue_setup_link: ReissueSetupLinkUseCase
    request_password_reset: RequestPasswordResetUseCase
    set_password_with_token: SetPasswordWithTokenUseCase
    authorize_action: AuthorizeActionUseCase
    guard: dependencies.IdentityGuard
    # Stage 13.6 — os módulos ligados do restaurante (ADR 13.6.0001).
    get_module_settings: GetModuleSettingsUseCase
    update_module_settings: UpdateModuleSettingsUseCase


@dataclass(frozen=True)
class IdentityModule:
    """O contêiner das rotas e o que os outros módulos leem."""

    container: IdentityDependencies
    facades: IdentityFacades


def wire_identity(common: Common) -> IdentityModule:
    """Monta identity e as fachadas dele."""
    cfg = common.settings
    restaurants = PostgresRestaurantRepository(common.engine)
    units = PostgresUnitRepository(common.engine)
    users = PostgresUserRepository(common.engine)
    sessions = PostgresSessionRepository(common.engine)
    setup_tokens = PostgresPasswordSetupTokenRepository(common.engine)
    module_settings = PostgresModuleSettingsRepository(common.engine)
    # A unidade de trabalho é chaveada pelo `Engine` dos repositórios acima (ADR 2.6.0001).
    unit_of_work = PostgresUnitOfWork(common.engine)
    hasher = Argon2PasswordHasher()
    setup_token_issuer = Sha256SetupTokenIssuer()
    token_issuer = JwtTokenIssuer(secret_key=cfg.jwt_secret_key, algorithm=cfg.jwt_algorithm)

    # Os prazos vêm da configuração, nunca de literal no use case: o do access é a janela de
    # revogação do produto. O convite tolera dias, a redefinição de senha é emergência de minutos,
    # e o link entregue em mãos tem o seu.
    access_ttl = timedelta(minutes=cfg.access_token_ttl_minutes)
    refresh_ttl = timedelta(days=cfg.refresh_token_ttl_days)
    invitation_ttl = timedelta(hours=cfg.invitation_token_ttl_hours)
    reset_ttl = timedelta(minutes=cfg.password_reset_token_ttl_minutes)
    handover_ttl = timedelta(hours=cfg.handover_link_ttl_hours)

    # O mesmo objeto decide nas rotas, nos use cases e na fachada de acesso (ADR 2.7.0001).
    authorize_action = AuthorizeActionUseCase(users=users, units=units)
    guard = dependencies.IdentityGuard(token_issuer=token_issuer, authorize_action=authorize_action)
    get_my_account = GetMyAccountUseCase(users=users, restaurants=restaurants, units=units)

    def confirm_restaurant_account(request: Request) -> None:
        """401 se a conta não vale mais. A permissão é a que todo papel do restaurante detém."""
        actor = guard.authenticate(request)
        guard.authorize(actor, Permission.VIEW_MODULE_SETTINGS, tenant_id=actor.claims.tenant_id)

    container = IdentityDependencies(
        authenticate_user=AuthenticateUserUseCase(
            users=users,
            sessions=sessions,
            hasher=hasher,
            token_issuer=token_issuer,
            id_generator=common.id_generator,
            clock=common.clock,
            access_token_ttl=access_ttl,
            refresh_token_ttl=refresh_ttl,
            # Uma contagem para o login e outra para a redefinição (ADR 0.0.0038).
            attempts=AttemptGate(
                InMemoryRequestLimiter(),
                AttemptLimits(
                    per_origin=cfg.login_origin_limit, per_account=cfg.login_account_limit
                ),
            ),
        ),
        refresh_session=RefreshSessionUseCase(
            users=users,
            sessions=sessions,
            token_issuer=token_issuer,
            id_generator=common.id_generator,
            clock=common.clock,
            access_token_ttl=access_ttl,
            refresh_token_ttl=refresh_ttl,
            unit_of_work=unit_of_work,
        ),
        revoke_session=RevokeSessionUseCase(
            sessions=sessions, token_issuer=token_issuer, clock=common.clock
        ),
        provision_restaurant=ProvisionRestaurantUseCase(
            restaurants=restaurants,
            users=users,
            hasher=hasher,
            tokens=setup_tokens,
            token_issuer=setup_token_issuer,
            email_sender=common.email_sender,
            id_generator=common.id_generator,
            clock=common.clock,
            invitation_ttl=invitation_ttl,
            base_url=cfg.app_base_url,
            unit_of_work=unit_of_work,
            authorizer=authorize_action,
        ),
        create_unit=CreateUnitUseCase(
            units=units,
            restaurants=restaurants,
            id_generator=common.id_generator,
            authorizer=authorize_action,
        ),
        update_unit=UpdateUnitUseCase(
            units=units, unit_of_work=unit_of_work, authorizer=authorize_action
        ),
        get_my_account=get_my_account,
        change_my_name=ChangeMyNameUseCase(users=users),
        start_impersonation=StartImpersonationUseCase(
            users=users,
            restaurants=restaurants,
            sessions=sessions,
            token_issuer=token_issuer,
            id_generator=common.id_generator,
            clock=common.clock,
            access_token_ttl=access_ttl,
            refresh_token_ttl=refresh_ttl,
            authorizer=authorize_action,
        ),
        list_platform_restaurants=ListPlatformRestaurantsUseCase(
            restaurants=restaurants,
            units=units,
            users=users,
            tokens=setup_tokens,
            authorizer=authorize_action,
        ),
        create_user=CreateUserUseCase(
            users=users,
            restaurants=restaurants,
            units=units,
            hasher=hasher,
            id_generator=common.id_generator,
            authorizer=authorize_action,
        ),
        list_users=ListUsersUseCase(users=users, tokens=setup_tokens, authorizer=authorize_action),
        update_user_access=UpdateUserAccessUseCase(
            users=users,
            units=units,
            sessions=sessions,
            tokens=setup_tokens,
            clock=common.clock,
            unit_of_work=unit_of_work,
            authorizer=authorize_action,
        ),
        change_account_status=ChangeAccountStatusUseCase(
            users=users,
            sessions=sessions,
            tokens=setup_tokens,
            clock=common.clock,
            unit_of_work=unit_of_work,
            authorizer=authorize_action,
        ),
        invite_user=InviteUserUseCase(
            users=users,
            restaurants=restaurants,
            units=units,
            hasher=hasher,
            tokens=setup_tokens,
            token_issuer=setup_token_issuer,
            email_sender=common.email_sender,
            id_generator=common.id_generator,
            clock=common.clock,
            invitation_ttl=invitation_ttl,
            base_url=cfg.app_base_url,
            unit_of_work=unit_of_work,
            authorizer=authorize_action,
        ),
        # Stage 2.7 — o convite de dono pela plataforma, com o **mesmo**
        # `AuthorizeActionUseCase` do guard das rotas e da fachada de acesso: uma
        # decisão, não duas (ADR 2.7.0001 §Decision 2).
        invite_owner=InviteOwnerUseCase(
            users=users,
            restaurants=restaurants,
            hasher=hasher,
            tokens=setup_tokens,
            token_issuer=setup_token_issuer,
            email_sender=common.email_sender,
            id_generator=common.id_generator,
            clock=common.clock,
            invitation_ttl=invitation_ttl,
            base_url=cfg.app_base_url,
            unit_of_work=unit_of_work,
            authorizer=authorize_action,
        ),
        correct_owner_email=CorrectOwnerEmailUseCase(
            users=users,
            tokens=setup_tokens,
            token_issuer=setup_token_issuer,
            email_sender=common.email_sender,
            id_generator=common.id_generator,
            clock=common.clock,
            invitation_ttl=invitation_ttl,
            base_url=cfg.app_base_url,
            unit_of_work=unit_of_work,
            authorizer=authorize_action,
        ),
        reissue_setup_link=ReissueSetupLinkUseCase(
            users=users,
            tokens=setup_tokens,
            token_issuer=setup_token_issuer,
            id_generator=common.id_generator,
            clock=common.clock,
            handover_ttl=handover_ttl,
            base_url=cfg.app_base_url,
            unit_of_work=unit_of_work,
            authorizer=authorize_action,
        ),
        request_password_reset=RequestPasswordResetUseCase(
            users=users,
            tokens=setup_tokens,
            token_issuer=setup_token_issuer,
            email_sender=common.email_sender,
            id_generator=common.id_generator,
            clock=common.clock,
            reset_ttl=reset_ttl,
            base_url=cfg.app_base_url,
            unit_of_work=unit_of_work,
            attempts=AttemptGate(
                InMemoryRequestLimiter(),
                AttemptLimits(
                    per_origin=cfg.password_reset_origin_limit,
                    per_account=cfg.password_reset_account_limit,
                ),
            ),
        ),
        set_password_with_token=SetPasswordWithTokenUseCase(
            users=users,
            sessions=sessions,
            tokens=setup_tokens,
            token_issuer=setup_token_issuer,
            hasher=hasher,
            clock=common.clock,
            unit_of_work=unit_of_work,
        ),
        authorize_action=authorize_action,
        guard=guard,
        get_module_settings=GetModuleSettingsUseCase(
            module_settings=module_settings, authorizer=authorize_action
        ),
        update_module_settings=UpdateModuleSettingsUseCase(
            module_settings=module_settings, authorizer=authorize_action
        ),
    )
    facades = IdentityFacades(
        access=IdentityAccessFacade(authorize_action=authorize_action),
        authenticate_request=guard.authenticate_principal,
        confirm_account=confirm_restaurant_account,
        accounts=IdentityFacade(
            provision_account=ProvisionAccountUseCase(
                users=users,
                restaurants=restaurants,
                units=units,
                hasher=hasher,
                tokens=setup_tokens,
                token_issuer=setup_token_issuer,
                id_generator=common.id_generator,
                clock=common.clock,
                invitation_ttl=invitation_ttl,
                handover_ttl=handover_ttl,
                base_url=cfg.app_base_url,
                unit_of_work=unit_of_work,
            ),
            send_invitation=SendInvitationUseCase(email_sender=common.email_sender),
            revoke_all_sessions=RevokeAllSessionsUseCase(sessions=sessions, clock=common.clock),
            get_account_role=GetAccountRoleUseCase(users=users),
            find_account_by_email=FindAccountByEmailUseCase(users=users),
            get_login_emails=GetLoginEmailsUseCase(users=users),
        ),
        account_names=IdentityAccountNameFacade(ReadAccountNamesUseCase(users=users)),
        audience=IdentityAudienceFacade(ReadUnitAudienceUseCase(users=users, units=units)),
        modules=IdentityModuleFacade(
            read_module_settings=ReadModuleSettingsUseCase(module_settings=module_settings)
        ),
        restaurants=IdentityRestaurantFacade(ReadRestaurantDirectoryUseCase(restaurants, units)),
        signup=IdentitySignupFacade(
            check_email=CheckEmailRegisteredUseCase(users=users),
            open_restaurant=OpenRestaurantUseCase(
                restaurants=restaurants,
                users=users,
                hasher=hasher,
                tokens=setup_tokens,
                token_issuer=setup_token_issuer,
                id_generator=common.id_generator,
                clock=common.clock,
                invitation_ttl=invitation_ttl,
                base_url=cfg.app_base_url,
                unit_of_work=unit_of_work,
            ),
        ),
        units=IdentityUnitFacade(get_unit_timezone=GetUnitTimezoneUseCase(units=units)),
        visible_units=IdentityVisibleUnitsFacade(get_my_account=get_my_account),
    )
    return IdentityModule(container=container, facades=facades)


def wire_identity_http(deps: IdentityDependencies) -> ModuleHttp:
    """As rotas de identity."""
    return ModuleHttp(
        routers=(router.router,),
        dependency_overrides={
            router._get_authenticate_user: lambda: deps.authenticate_user,
            router._get_refresh_session: lambda: deps.refresh_session,
            router._get_revoke_session: lambda: deps.revoke_session,
            router._get_provision_restaurant: lambda: deps.provision_restaurant,
            router._get_create_unit: lambda: deps.create_unit,
            router._get_update_unit: lambda: deps.update_unit,
            router._get_create_user: lambda: deps.create_user,
            router._get_list_users: lambda: deps.list_users,
            router._get_update_user_access: lambda: deps.update_user_access,
            router._get_change_account_status: lambda: deps.change_account_status,
            router._get_get_my_account: lambda: deps.get_my_account,
            router._get_change_my_name: lambda: deps.change_my_name,
            router._get_start_impersonation: lambda: deps.start_impersonation,
            router._get_list_platform_restaurants: lambda: deps.list_platform_restaurants,
            router._get_invite_user: lambda: deps.invite_user,
            router._get_invite_owner: lambda: deps.invite_owner,
            router._get_correct_owner_email: lambda: deps.correct_owner_email,
            router._get_reissue_setup_link: lambda: deps.reissue_setup_link,
            router._get_request_password_reset: lambda: deps.request_password_reset,
            router._get_set_password_with_token: lambda: deps.set_password_with_token,
            router._get_guard: lambda: deps.guard,
            router._get_get_module_settings: lambda: deps.get_module_settings,
            router._get_update_module_settings: lambda: deps.update_module_settings,
        },
        register_error_handlers=(error_handlers.register_identity_error_handlers,),
    )


def wire_identity_command(engine: Engine) -> IdentitySystemActorFacade:
    """A emissão do ator de sistema, que só `wire_command_dependencies` recebe."""
    return IdentitySystemActorFacade(IssueSystemActorUseCase(PostgresRestaurantRepository(engine)))
