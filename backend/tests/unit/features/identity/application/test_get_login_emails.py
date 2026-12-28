"""Testes do use case `get_login_emails` — issue #322 (ADR 4.6.0001 §4).

O que se protege: o e-mail devolvido é o **da conta pedida**, normalizado; só conta do
tenant pedido entra — a de outro restaurante e a sem restaurante (`platform_admin`) ficam
fora, como a desconhecida —; nada além dos ids pedidos; a consulta não escreve; e a falha
do repositório sobe como é, porque um lote vazio no lugar dela faria o aviso de
publicação tratar "o banco caiu" como "ninguém tem login".
"""

import pytest

from restaurant_hub.features.identity.application.dtos.commands import GetLoginEmailsCommand
from restaurant_hub.features.identity.application.dtos.identifiers import PasswordHash
from restaurant_hub.features.identity.application.dtos.results import LoginEmailResult
from restaurant_hub.features.identity.application.use_cases.get_login_emails import (
    GetLoginEmailsUseCase,
)
from restaurant_hub.features.identity.domain.entities.user import User
from restaurant_hub.features.identity.domain.value_objects.email import Email
from restaurant_hub.features.identity.domain.value_objects.identifiers import (
    RestaurantId,
    UserId,
)
from restaurant_hub.features.identity.domain.value_objects.role import Role
from tests.fakes.features.identity.in_memory_user_repository import InMemoryUserRepository

pytestmark = pytest.mark.unit

_T1 = RestaurantId("rest-1")
_T2 = RestaurantId("rest-2")
_HASH = PasswordHash("hashed::s3nha")


def _usuarios() -> InMemoryUserRepository:
    users = InMemoryUserRepository()
    for user_id, email, role, tenant in (
        ("ana", "Ana@Cantina.com", Role.EMPLOYEE, _T1),
        ("ger", "ger@cantina.com", Role.MANAGER, _T1),
        ("dani", "dani@outra.com", Role.EMPLOYEE, _T2),
        ("adm", "adm@plataforma.com", Role.PLATFORM_ADMIN, None),
    ):
        users.add(User(id=UserId(user_id), email=Email(email), role=role, tenant_id=tenant), _HASH)
    return users


def _ler(
    users: InMemoryUserRepository, tenant: RestaurantId, *ids: str
) -> tuple[LoginEmailResult, ...]:
    return GetLoginEmailsUseCase(users).execute(
        GetLoginEmailsCommand(tenant_id=tenant, user_ids=frozenset(UserId(i) for i in ids))
    )


def test_uma_entrada_por_conta_pedida_do_tenant_em_ordem_de_id() -> None:
    assert _ler(_usuarios(), _T1, "ger", "ana") == (
        LoginEmailResult(user_id=UserId("ana"), email=Email("ana@cantina.com")),
        LoginEmailResult(user_id=UserId("ger"), email=Email("ger@cantina.com")),
    )


def test_so_os_pedidos_entram() -> None:
    assert _ler(_usuarios(), _T1, "ana") == (
        LoginEmailResult(user_id=UserId("ana"), email=Email("ana@cantina.com")),
    )
    assert _ler(_usuarios(), _T1) == ()


def test_conta_desconhecida_de_outro_tenant_ou_sem_tenant_e_omitida() -> None:
    users = _usuarios()

    assert _ler(users, _T1, "ana", "nunca-existiu", "dani", "adm") == (
        LoginEmailResult(user_id=UserId("ana"), email=Email("ana@cantina.com")),
    )
    assert _ler(users, _T2, "ana", "dani") == (
        LoginEmailResult(user_id=UserId("dani"), email=Email("dani@outra.com")),
    )


def test_a_consulta_nao_altera_o_repositorio() -> None:
    users = _usuarios()
    antes = (dict(users.users), dict(users.password_hashes), list(users.memberships))

    _ler(users, _T1, "ana", "ger")

    assert (dict(users.users), dict(users.password_hashes), list(users.memberships)) == antes


def test_falha_do_repositorio_sobe_na_mesma_instancia() -> None:
    falha = RuntimeError("banco fora")

    class _RepositorioQueFalha(InMemoryUserRepository):
        def find_by_id(self, user_id: UserId) -> User | None:
            raise falha

    with pytest.raises(RuntimeError) as excinfo:
        _ler(_RepositorioQueFalha(), _T1, "ana")

    assert excinfo.value is falha


def test_conta_desativada_e_omitida_e_volta_quando_reativada() -> None:
    """Issue #259 (ADR 0.0.0036) — o aviso de escala não vai para quem não entra mais."""
    users = _usuarios()
    ana = users.users[UserId("ana")]

    users.update_active(ana.deactivate())
    assert [e.user_id for e in _ler(users, _T1, "ana", "ger")] == ["ger"]

    users.update_active(ana.reactivate())
    assert [e.user_id for e in _ler(users, _T1, "ana", "ger")] == ["ana", "ger"]
