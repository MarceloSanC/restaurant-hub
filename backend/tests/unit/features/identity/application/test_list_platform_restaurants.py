"""O diretório de restaurantes do admin da plataforma (issue #282, ADR 0.0.0029)."""

from datetime import UTC, datetime, timedelta

import pytest

from restaurant_hub.features.identity.application.dtos.commands import (
    ListPlatformRestaurantsCommand,
)
from restaurant_hub.features.identity.application.dtos.identifiers import (
    PasswordHash,
    SetupTokenId,
)
from restaurant_hub.features.identity.application.dtos.setup_tokens import (
    PasswordSetupToken,
    SetupTokenPurpose,
)
from restaurant_hub.features.identity.application.errors import PermissionDeniedError
from restaurant_hub.features.identity.application.use_cases.authorize_action import (
    AuthorizeActionUseCase,
)
from restaurant_hub.features.identity.application.use_cases.list_platform_restaurants import (
    ListPlatformRestaurantsUseCase,
)
from restaurant_hub.features.identity.domain.entities.restaurant import Restaurant
from restaurant_hub.features.identity.domain.entities.unit import Unit
from restaurant_hub.features.identity.domain.entities.user import User
from restaurant_hub.features.identity.domain.value_objects.email import Email
from restaurant_hub.features.identity.domain.value_objects.identifiers import (
    RestaurantId,
    UnitId,
    UserId,
)
from restaurant_hub.features.identity.domain.value_objects.role import Role
from tests.fakes.features.identity.in_memory_password_setup_token_repository import (
    InMemoryPasswordSetupTokenRepository,
)
from tests.fakes.features.identity.in_memory_restaurant_repository import (
    InMemoryRestaurantRepository,
)
from tests.fakes.features.identity.in_memory_unit_repository import InMemoryUnitRepository
from tests.fakes.features.identity.in_memory_user_repository import InMemoryUserRepository

pytestmark = pytest.mark.unit

_AGORA = datetime(2026, 12, 29, 12, 0, tzinfo=UTC)


def _mundo() -> tuple[ListPlatformRestaurantsUseCase, InMemoryUserRepository]:
    users = InMemoryUserRepository()
    restaurants = InMemoryRestaurantRepository()
    units = InMemoryUnitRepository()
    users.add(
        User(id=UserId("adm"), email=Email("adm@x.com"), role=Role.PLATFORM_ADMIN, tenant_id=None),
        PasswordHash("h"),
    )
    # Fora de ordem; "r-2" e "r-1" empatam no nome e o id desempata.
    for rid, nome in (("r-z", "Zeca"), ("r-2", "Bistrô"), ("r-1", "Bistrô"), ("r-v", "Vazio")):
        restaurants.add(Restaurant(id=RestaurantId(rid), name=nome))
    for uid, rid, nome in (("u-3", "r-z", "Praia"), ("u-2", "r-z", "Centro"), ("u-1", "r-1", "Sé")):
        units.add(Unit(id=UnitId(uid), restaurant_id=RestaurantId(rid), name=nome))
    for conta, email, papel in (
        ("dono", "d@x.com", Role.OWNER),
        ("convidado", "c@x.com", Role.OWNER),
        ("gerente", "a@x.com", Role.MANAGER),
    ):
        users.add(
            User(id=UserId(conta), email=Email(email), role=papel, tenant_id=RestaurantId("r-1")),
            PasswordHash("h"),
        )
    tokens = InMemoryPasswordSetupTokenRepository()
    for conta in ("convidado", "gerente"):
        tokens.add(
            PasswordSetupToken(
                id=SetupTokenId(f"convite-{conta}"),
                user_id=UserId(conta),
                purpose=SetupTokenPurpose.INVITATION,
                token_fingerprint=f"tfp::{conta}",
                issued_at=_AGORA,
                expires_at=_AGORA + timedelta(hours=72),
            )
        )
    authorizer = AuthorizeActionUseCase(users, units)
    return ListPlatformRestaurantsUseCase(restaurants, units, users, tokens, authorizer), users


def test_lista_restaurantes_e_unidades_em_ordem_de_nome() -> None:
    use_case, _ = _mundo()

    diretorio = use_case.execute(ListPlatformRestaurantsCommand(actor_id=UserId("adm")))

    assert [(r.id, r.name) for r in diretorio] == [
        ("r-1", "Bistrô"),
        ("r-2", "Bistrô"),
        ("r-v", "Vazio"),
        ("r-z", "Zeca"),
    ]
    assert [u.name for u in diretorio[3].units] == ["Centro", "Praia"]
    assert [u.id for u in diretorio[0].units] == ["u-1"]
    assert diretorio[2].units == ()
    assert diretorio[3].units[0].timezone == "America/Sao_Paulo"


def test_cada_restaurante_traz_os_seus_donos_com_a_situacao_e_so_eles() -> None:
    """Issue #451 — é por aqui que a plataforma acha o convite a corrigir."""
    use_case, _ = _mundo()

    diretorio = use_case.execute(ListPlatformRestaurantsCommand(actor_id=UserId("adm")))

    assert [(o.id, o.email.value, o.status.value) for o in diretorio[0].owners] == [
        ("convidado", "c@x.com", "pending"),
        ("dono", "d@x.com", "active"),
    ]
    assert all(r.owners == () for r in diretorio[1:])


def test_dono_nao_le_o_diretorio() -> None:
    use_case, _ = _mundo()

    with pytest.raises(PermissionDeniedError):
        use_case.execute(ListPlatformRestaurantsCommand(actor_id=UserId("dono")))


def test_sessao_de_acesso_nao_le_o_diretorio() -> None:
    use_case, _ = _mundo()

    with pytest.raises(PermissionDeniedError):
        use_case.execute(
            ListPlatformRestaurantsCommand(
                actor_id=UserId("adm"), acting_tenant_id=RestaurantId("r-1")
            )
        )
