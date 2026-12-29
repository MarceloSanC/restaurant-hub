"""O principal efetivo de quem age — uma cópia só (ADR 0.0.0029, ADR 0.0.0036).

O `platform_admin` escolhe um restaurante e recebe uma sessão que age como **dono**
nele. O token não se passa por um dono real: o sujeito é o próprio admin, e o papel
efetivo e o tenant vêm do acesso. Não há linha em `users` com esse papel: o `User`
efetivo é montado aqui, em memória, a partir da conta **gravada** do admin.

**A conta é reconsultada, não confiada.** Quem chama já leu a conta do sujeito no
repositório; se ela não é mais `platform_admin`, o token que diz agir como dono não
vale (401, a faixa da credencial inválida). Assim, rebaixar ou trocar a conta corta o
acesso na requisição seguinte, sem esperar o access token expirar.

**Conta desativada não age** (issue #259, ADR 0.0.0036), em sessão nenhuma: 401, pela
mesma conta gravada. É o que tira o valor do access token ainda não vencido, em todo BC.

Os leitores são a decisão de acesso (`AuthorizeActionUseCase`), a leitura da
própria conta (`GET /me`) e a emissão/rotação da sessão. Uma regra de
acesso tem uma cópia só (ADR 0.0.0020 §Decision 3).
"""

from restaurant_hub.features.identity.application.dtos.tokens import AccessTokenClaims
from restaurant_hub.features.identity.application.errors import InvalidAccessTokenError
from restaurant_hub.features.identity.domain.entities.user import User
from restaurant_hub.features.identity.domain.value_objects.identifiers import RestaurantId
from restaurant_hub.features.identity.domain.value_objects.role import Role


def acting_tenant_of(claims: AccessTokenClaims) -> RestaurantId | None:
    """O tenant em que o token age como dono, ou `None` numa sessão normal.

    Só a claim `act` marca a sessão de acesso; o tenant é o do próprio token (a
    coerência dos dois é garantida na construção das claims).
    """
    return claims.tenant_id if claims.act_subject is not None else None


def effective_actor(user: User, acting_tenant_id: RestaurantId | None) -> User:
    """A conta como ela age: ela mesma, ou o admin como dono de `acting_tenant_id`.

    Raises:
        InvalidAccessTokenError: a conta está desativada; ou há acesso como dono, e a conta
            não é `platform_admin`.
    """
    if not user.is_active:
        raise InvalidAccessTokenError()
    if acting_tenant_id is None:
        return user
    if user.role is not Role.PLATFORM_ADMIN:
        raise InvalidAccessTokenError()
    return User(
        id=user.id,
        email=user.email,
        role=Role.OWNER,
        tenant_id=acting_tenant_id,
        name=user.name,
    )
