"""O nome de quem lançou, dos adapters dos três consumidores ao use case (ADR 0.0.0039 §5)."""

from collections.abc import Callable, Collection, Mapping
from typing import Any

import pytest

from restaurant_hub.features.identity.application.dtos.identifiers import PasswordHash
from restaurant_hub.features.identity.application.facade import IdentityAccountNameFacade
from restaurant_hub.features.identity.application.use_cases.read_account_names import (
    ReadAccountNamesUseCase,
)
from restaurant_hub.features.identity.domain.entities.user import User
from restaurant_hub.features.identity.domain.value_objects.email import Email
from restaurant_hub.features.identity.domain.value_objects.identifiers import (
    RestaurantId,
    UserId,
)
from restaurant_hub.features.identity.domain.value_objects.person_name import PersonName
from restaurant_hub.features.identity.domain.value_objects.role import Role
from restaurant_hub.features.inventory.adapters.out.identity import (
    local_author_names as inventory_adapter,
)
from restaurant_hub.features.ordering.adapters.out.identity import (
    local_author_names as ordering_adapter,
)
from restaurant_hub.features.pos.adapters.out.identity import local_author_names as pos_adapter
from tests.fakes.features.identity.in_memory_user_repository import InMemoryUserRepository
from tests.fakes.features.inventory import in_memory_author_names as inventory_fake
from tests.fakes.features.ordering import in_memory_author_names as ordering_fake
from tests.fakes.features.pos import in_memory_author_names as pos_fake

pytestmark = pytest.mark.unit

_A, _B = RestaurantId("rest-a"), RestaurantId("rest-b")
_TODAS = ("ana", "saiu", "sem-nome", "de-b", "admin", "nada")
_Leitura = Callable[[str, frozenset[str]], Mapping[str, str]]


class _Contadas(InMemoryUserRepository):
    """Conta as leituras em lote e proíbe a leitura conta a conta."""

    def __init__(self) -> None:
        super().__init__()
        self.lotes = 0

    def find_by_id(self, user_id: UserId) -> User | None:
        raise AssertionError(user_id)

    def list_names(
        self, tenant_id: RestaurantId, user_ids: Collection[UserId]
    ) -> Mapping[UserId, PersonName]:
        self.lotes += 1
        return super().list_names(tenant_id, user_ids)


@pytest.fixture
def contas() -> _Contadas:
    users = _Contadas()
    for id_, role, tenant, nome in (
        ("ana", Role.MANAGER, _A, "Ana"),
        ("saiu", Role.EMPLOYEE, _A, "Zé"),
        ("sem-nome", Role.OWNER, _A, None),
        ("de-b", Role.OWNER, _B, "Bia"),
        ("admin", Role.PLATFORM_ADMIN, None, "Plataforma"),
    ):
        user = User(
            id=UserId(id_),
            email=Email(f"{id_}@x.com"),
            role=role,
            tenant_id=tenant,
            name=None if nome is None else PersonName(nome),
        )
        users.add(user, PasswordHash("h"))
        if id_ == "saiu":
            users.update_active(user.deactivate())
    return users


def _adapter(contas: InMemoryUserRepository, nome: str) -> _Leitura:
    fachada = IdentityAccountNameFacade(ReadAccountNamesUseCase(contas))
    adapters: dict[str, Any] = {
        "inventory": inventory_adapter.LocalAuthorNames,
        "ordering": ordering_adapter.LocalAuthorNames,
        "pos": pos_adapter.LocalAuthorNames,
    }
    leitura: _Leitura = adapters[nome](fachada).names_of
    return leitura


def _fake(nome: str) -> _Leitura:
    fakes: dict[str, Any] = {
        "inventory": inventory_fake.InMemoryAuthorNames,
        "ordering": ordering_fake.InMemoryAuthorNames,
        "pos": pos_fake.InMemoryAuthorNames,
    }
    fake = fakes[nome]()
    for tenant, conta, pessoa in ((_A, "ana", "Ana"), (_A, "saiu", "Zé"), (_B, "de-b", "Bia")):
        fake.set_name(tenant, conta, pessoa)
    leitura: _Leitura = fake.names_of
    return leitura


@pytest.mark.parametrize("forma", ["adapter", "fake"])
@pytest.mark.parametrize("bc", ["inventory", "ordering", "pos"])
def test_so_conta_pedida_do_restaurante_que_tem_nome(
    contas: _Contadas, bc: str, forma: str
) -> None:
    """L-AN1 e L-AN2, no fake e no adapter de cada BC; a desativada segue com nome."""
    ler = _adapter(contas, bc) if forma == "adapter" else _fake(bc)

    assert ler("rest-a", frozenset(_TODAS)) == {"ana": "Ana", "saiu": "Zé"}
    assert ler("rest-a", frozenset({"saiu"})) == {"saiu": "Zé"}
    assert ler("rest-b", frozenset(_TODAS)) == {"de-b": "Bia"}


def test_a_pagina_inteira_e_uma_leitura_e_sem_conta_nenhuma_nao_ha_leitura(
    contas: _Contadas,
) -> None:
    ler = _adapter(contas, "inventory")

    assert ler("rest-a", frozenset()) == {}
    assert contas.lotes == 0

    ler("rest-a", frozenset(_TODAS))
    assert contas.lotes == 1
