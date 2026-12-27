"""O admin da plataforma abre uma sessão que age como dono (issue #282, ADR 0.0.0029).

A autorização em si (só `manage_platform`, primeira instrução) é fixada pela tabela de
`test_use_cases_authorize.py`; aqui, o que a sessão emitida carrega e o que não faz.
"""

import logging
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from restaurant_hub.features.identity.application.dtos.commands import (
    AuthorizeActionCommand,
    StartImpersonationCommand,
)
from restaurant_hub.features.identity.application.dtos.identifiers import PasswordHash, SessionId
from restaurant_hub.features.identity.application.dtos.session import Session
from restaurant_hub.features.identity.application.errors import (
    InvalidAccessTokenError,
    PermissionDeniedError,
    RestaurantNotFoundError,
)
from restaurant_hub.features.identity.application.use_cases._owner_access import acting_tenant_of
from restaurant_hub.features.identity.application.use_cases.authorize_action import (
    AuthorizeActionUseCase,
)
from restaurant_hub.features.identity.application.use_cases.start_impersonation import (
    StartImpersonationUseCase,
)
from restaurant_hub.features.identity.domain.entities.restaurant import Restaurant
from restaurant_hub.features.identity.domain.entities.user import User
from restaurant_hub.features.identity.domain.value_objects.email import Email
from restaurant_hub.features.identity.domain.value_objects.identifiers import (
    RestaurantId,
    UserId,
)
from restaurant_hub.features.identity.domain.value_objects.permission import Permission
from restaurant_hub.features.identity.domain.value_objects.role import Role
from tests.fakes.features.identity.fake_token_issuer import FakeTokenIssuer
from tests.fakes.features.identity.in_memory_restaurant_repository import (
    InMemoryRestaurantRepository,
)
from tests.fakes.features.identity.in_memory_session_repository import (
    InMemorySessionRepository,
)
from tests.fakes.features.identity.in_memory_unit_repository import InMemoryUnitRepository
from tests.fakes.features.identity.in_memory_user_repository import InMemoryUserRepository
from tests.fakes.shared.fake_clock import FakeClock
from tests.fakes.shared.fake_id_generator import FakeIdGenerator

pytestmark = pytest.mark.unit

_NOW = datetime(2026, 12, 12, 15, 0, tzinfo=UTC)
_ADMIN = UserId("adm-1")
_REST = RestaurantId("rest-a")


class _Mundo:
    def __init__(self) -> None:
        self.users = InMemoryUserRepository()
        self.restaurants = InMemoryRestaurantRepository()
        self.sessions = InMemorySessionRepository()
        self.issuer = FakeTokenIssuer()
        self.restaurants.add(Restaurant(id=_REST, name="Cantina"))
        self.users.add(
            User(id=_ADMIN, email=Email("adm@x.com"), role=Role.PLATFORM_ADMIN, tenant_id=None),
            PasswordHash("h"),
        )
        self.users.add(
            User(id=UserId("dono"), email=Email("dono@x.com"), role=Role.OWNER, tenant_id=_REST),
            PasswordHash("h"),
        )
        self.sessions.add(
            Session(
                id=SessionId("sess-admin"),
                user_id=_ADMIN,
                refresh_token_fingerprint="fp::admin",
                issued_at=_NOW - timedelta(hours=1),
                expires_at=_NOW + timedelta(days=14),
            )
        )
        self.use_case = StartImpersonationUseCase(
            users=self.users,
            restaurants=self.restaurants,
            sessions=self.sessions,
            token_issuer=self.issuer,
            id_generator=FakeIdGenerator(),
            clock=FakeClock(_NOW),
            access_token_ttl=timedelta(minutes=15),
            refresh_token_ttl=timedelta(days=14),
            authorizer=AuthorizeActionUseCase(self.users, InMemoryUnitRepository()),
        )

    def acessar(
        self,
        actor: UserId = _ADMIN,
        restaurant: RestaurantId = _REST,
        acting: RestaurantId | None = None,
        source: str = "sess-admin",
    ) -> object:
        return self.use_case.execute(
            StartImpersonationCommand(
                actor_id=actor,
                restaurant_id=restaurant,
                source_session_id=SessionId(source),
                acting_tenant_id=acting,
            )
        )

    def sessoes_de_acesso(self) -> list[Session]:
        return [s for s in self.sessions.sessions.values() if s.acting_tenant_id is not None]


def test_emite_token_de_dono_com_o_admin_no_sub_e_no_act() -> None:
    mundo = _Mundo()

    mundo.acessar()

    (claims,) = mundo.issuer.issued_claims
    assert claims.subject == _ADMIN
    assert claims.act_subject == _ADMIN
    assert claims.role is Role.OWNER
    assert claims.tenant_id == _REST
    assert claims.expires_at == _NOW + timedelta(minutes=15)


def test_grava_sessao_propria_do_admin_com_o_restaurante() -> None:
    mundo = _Mundo()

    resultado = mundo.acessar()

    (sessao,) = mundo.sessoes_de_acesso()
    assert sessao.user_id == _ADMIN
    assert sessao.acting_tenant_id == _REST
    assert sessao.refresh_token_fingerprint == mundo.issuer.fingerprint(
        resultado.refresh_token  # type: ignore[attr-defined]
    )


def test_restaurante_inexistente_e_404_sem_sessao() -> None:
    mundo = _Mundo()

    with pytest.raises(RestaurantNotFoundError):
        mundo.acessar(restaurant=RestaurantId("fantasma"))
    assert mundo.sessoes_de_acesso() == []
    assert mundo.issuer.issued_claims == []


def test_sessao_de_acesso_nao_emite_outra() -> None:
    mundo = _Mundo()

    with pytest.raises(PermissionDeniedError):
        mundo.acessar(acting=_REST)
    assert mundo.sessoes_de_acesso() == []


def test_dono_de_verdade_nao_acessa() -> None:
    mundo = _Mundo()

    with pytest.raises(PermissionDeniedError):
        mundo.acessar(actor=UserId("dono"))


def test_registra_o_inicio_do_acesso_no_log(caplog: pytest.LogCaptureFixture) -> None:
    mundo = _Mundo()

    with caplog.at_level(logging.INFO):
        mundo.acessar()

    (registro,) = [r for r in caplog.records if "acesso como dono" in r.getMessage()]
    mensagem = registro.getMessage()
    assert "admin=adm-1" in mensagem
    assert "restaurante=rest-a" in mensagem
    assert _NOW.isoformat() in mensagem


def test_o_token_emitido_autoriza_como_dono_do_restaurante() -> None:
    """Ponta a ponta na application: o acesso do token vale na decisão de acesso."""
    mundo = _Mundo()
    mundo.acessar()
    (claims,) = mundo.issuer.issued_claims
    autorizar = AuthorizeActionUseCase(mundo.users, InMemoryUnitRepository())

    ator = autorizar.execute(
        AuthorizeActionCommand(
            actor_id=claims.subject,
            permission=Permission.MANAGE_TENANT,
            tenant_id=claims.tenant_id,
            acting_tenant_id=acting_tenant_of(claims),
        )
    )
    assert ator.role is Role.OWNER
    assert ator.actor_tenant_id == _REST


def _origem(mundo: _Mundo, campos: dict[str, Any]) -> None:
    """Troca a sessão de origem do admin por uma variante."""
    mundo.sessions.sessions[SessionId("sess-admin")] = replace(
        mundo.sessions.sessions[SessionId("sess-admin")], **campos
    )


@pytest.mark.parametrize(
    "campos",
    [
        pytest.param({"revoked_at": _NOW - timedelta(minutes=1)}, id="origem-revogada"),
        pytest.param({"expires_at": _NOW}, id="origem-expirada"),
        pytest.param({"user_id": UserId("dono")}, id="origem-de-outra-conta"),
        pytest.param({"acting_tenant_id": _REST}, id="origem-ja-e-acesso"),
    ],
)
def test_acesso_so_nasce_de_sessao_de_admin_viva(campos: dict[str, Any]) -> None:
    """Um access token de admin vazado não abre acesso depois do logout dele."""
    mundo = _Mundo()
    _origem(mundo, campos)

    with pytest.raises(InvalidAccessTokenError):
        mundo.acessar()
    assert list(mundo.sessions.sessions) == [SessionId("sess-admin")]
    assert mundo.issuer.issued_claims == []


def test_sessao_de_origem_desconhecida_e_credencial_invalida() -> None:
    mundo = _Mundo()

    with pytest.raises(InvalidAccessTokenError):
        mundo.acessar(source="fantasma")


def test_acesso_nao_dura_mais_que_a_sessao_de_origem() -> None:
    mundo = _Mundo()
    _origem(mundo, {"expires_at": _NOW + timedelta(hours=2)})

    resultado = mundo.acessar()

    (sessao,) = mundo.sessoes_de_acesso()
    assert sessao.expires_at == _NOW + timedelta(hours=2)
    assert resultado.refresh_token_expires_at == _NOW + timedelta(hours=2)  # type: ignore[attr-defined]
