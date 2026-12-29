"""Testes do use case `update_unit` (issues #236 e #451).

A forma da autorização (primeira instrução, requisito exato, recusa sem efeito) é
cobrada em `test_use_cases_authorize.py`. Aqui: a regra de negócio com o
autorizador que concede, e as faixas de recusa com o `AuthorizeActionUseCase` real.
"""

import pytest

from restaurant_hub.features.identity.application.dtos.commands import (
    UpdateUnitCommand,
)
from restaurant_hub.features.identity.application.dtos.identifiers import PasswordHash
from restaurant_hub.features.identity.application.errors import (
    PermissionDeniedError,
    TenantNotVisibleError,
    UnitNotFoundError,
    UnitNotVisibleError,
)
from restaurant_hub.features.identity.application.ports.out.action_authorizer import (
    ActionAuthorizer,
)
from restaurant_hub.features.identity.application.use_cases.authorize_action import (
    AuthorizeActionUseCase,
)
from restaurant_hub.features.identity.application.use_cases.update_unit import (
    UpdateUnitUseCase,
)
from restaurant_hub.features.identity.domain.entities.unit import Unit
from restaurant_hub.features.identity.domain.entities.user import User
from restaurant_hub.features.identity.domain.exceptions.errors import (
    InvalidNameError,
    InvalidTimezoneError,
)
from restaurant_hub.features.identity.domain.value_objects.email import Email
from restaurant_hub.features.identity.domain.value_objects.identifiers import (
    RestaurantId,
    UnitId,
    UserId,
)
from restaurant_hub.features.identity.domain.value_objects.role import Role
from tests.fakes.features.identity.in_memory_unit_of_work import InMemoryUnitOfWork
from tests.fakes.features.identity.in_memory_unit_repository import InMemoryUnitRepository
from tests.fakes.features.identity.in_memory_user_repository import InMemoryUserRepository
from tests.fakes.features.identity.stub_action_authorizers import (
    TEST_ACTOR_ID,
    RecordingActionAuthorizer,
)

pytestmark = pytest.mark.unit

_TENANT = RestaurantId("rest-a")
_OUTRO = RestaurantId("rest-b")
_U1 = UnitId("unit-a1")
_UB = UnitId("unit-b1")


def _unidades() -> InMemoryUnitRepository:
    units = InMemoryUnitRepository()
    units.add(Unit(id=_U1, restaurant_id=_TENANT, name="Centro"))
    units.add(Unit(id=_UB, restaurant_id=_OUTRO, name="Outra"))
    return units


def _use_case(units: InMemoryUnitRepository, autorizador: ActionAuthorizer) -> UpdateUnitUseCase:
    return UpdateUnitUseCase(units, InMemoryUnitOfWork(units), autorizador)


def _command(
    timezone: str | None = "America/Manaus",
    *,
    name: str | None = None,
    actor: UserId = TEST_ACTOR_ID,
    restaurant: RestaurantId = _TENANT,
    unit: UnitId = _U1,
) -> UpdateUnitCommand:
    return UpdateUnitCommand(
        actor_id=actor, restaurant_id=restaurant, unit_id=unit, name=name, timezone=timezone
    )


def test_altera_o_fuso_e_devolve_a_unidade_como_ficou() -> None:
    units = _unidades()
    use_case = _use_case(units, RecordingActionAuthorizer())

    result = use_case.execute(_command())

    assert (result.id, result.restaurant_id, result.name, result.timezone) == (
        "unit-a1",
        "rest-a",
        "Centro",
        "America/Manaus",
    )
    assert units.units[_U1].timezone == "America/Manaus"
    assert units.units[_UB].timezone == "America/Sao_Paulo"


def test_chave_fora_da_base_iana_levanta_e_nao_grava() -> None:
    units = _unidades()
    use_case = _use_case(units, RecordingActionAuthorizer())

    with pytest.raises(InvalidTimezoneError):
        use_case.execute(_command("Lua/Base"))

    assert units.units[_U1].timezone == "America/Sao_Paulo"


def _gravada(units: InMemoryUnitRepository) -> tuple[str, str]:
    unidade = units.units[_U1]
    return unidade.name, unidade.timezone


@pytest.mark.parametrize(
    ("nome", "fuso", "esperado"),
    [
        ("Centro novo", None, ("Centro novo", "America/Sao_Paulo")),
        ("Centro novo", "America/Manaus", ("Centro novo", "America/Manaus")),
        (None, "America/Manaus", ("Centro", "America/Manaus")),
        ("n" * 120, None, ("n" * 120, "America/Sao_Paulo")),
        ("Centro", None, ("Centro", "America/Sao_Paulo")),
    ],
)
def test_altera_so_o_que_o_command_traz(
    nome: str | None, fuso: str | None, esperado: tuple[str, str]
) -> None:
    units = _unidades()

    result = _use_case(units, RecordingActionAuthorizer()).execute(_command(fuso, name=nome))

    assert (result.name, result.timezone) == esperado
    assert _gravada(units) == esperado
    assert units.units[_UB].name == "Outra"


@pytest.mark.parametrize("nome", ["", "   ", "a\x00b", "\ud800", "n" * 121])
def test_nome_invalido_nao_grava_nem_o_fuso(nome: str) -> None:
    units = _unidades()

    with pytest.raises(InvalidNameError):
        _use_case(units, RecordingActionAuthorizer()).execute(_command(name=nome))

    assert _gravada(units) == ("Centro", "America/Sao_Paulo")


def test_fuso_invalido_nao_grava_nem_o_nome() -> None:
    units = _unidades()

    with pytest.raises(InvalidTimezoneError):
        _use_case(units, RecordingActionAuthorizer()).execute(_command("Lua/Base", name="Novo"))

    assert _gravada(units) == ("Centro", "America/Sao_Paulo")


def test_unidade_com_nome_gravado_antes_do_teto_aceita_trocar_so_o_fuso() -> None:
    units = InMemoryUnitRepository()
    units.add(Unit(id=_U1, restaurant_id=_TENANT, name="n" * 500))

    _use_case(units, RecordingActionAuthorizer()).execute(_command())

    assert _gravada(units) == ("n" * 500, "America/Manaus")


def test_unidade_ausente_depois_da_autorizacao_levanta_nao_encontrada() -> None:
    """Com o autorizador que concede tudo: a guarda do use case não confia nele."""
    use_case = _use_case(_unidades(), RecordingActionAuthorizer())

    with pytest.raises(UnitNotFoundError) as erro:
        use_case.execute(_command(unit=UnitId("fantasma")))

    assert erro.value.unit_id == "fantasma"


def test_unidade_de_outro_restaurante_nao_e_alterada_mesmo_se_o_autorizador_conceder() -> None:
    units = _unidades()
    use_case = _use_case(units, RecordingActionAuthorizer())

    with pytest.raises(UnitNotFoundError):
        use_case.execute(_command(unit=_UB))

    assert units.units[_UB].timezone == "America/Sao_Paulo"


# ---------------------------------------------------------------------------
# As faixas de recusa, com o autorizador real
# ---------------------------------------------------------------------------

_DONO_A = UserId("dono-a")
_DONO_B = UserId("dono-b")
_GERENTE_A = UserId("gerente-a")


def _com_autorizador_real() -> tuple[UpdateUnitUseCase, InMemoryUnitRepository]:
    units = _unidades()
    users = InMemoryUserRepository()
    for user_id, role, tenant in (
        (_DONO_A, Role.OWNER, _TENANT),
        (_DONO_B, Role.OWNER, _OUTRO),
        (_GERENTE_A, Role.MANAGER, _TENANT),
    ):
        users.add(
            User(id=user_id, email=Email(f"{user_id}@x.com"), role=role, tenant_id=tenant),
            PasswordHash("hashed::x"),
            (),
        )
    autorizador = AuthorizeActionUseCase(users=users, units=units)
    return _use_case(units, autorizador), units


def test_o_dono_do_tenant_altera() -> None:
    use_case, units = _com_autorizador_real()

    use_case.execute(_command(actor=_DONO_A))

    assert units.units[_U1].timezone == "America/Manaus"


@pytest.mark.parametrize(
    ("ator", "restaurante", "unidade", "erro"),
    [
        # Sem `manage_tenant`.
        (_GERENTE_A, _TENANT, _U1, PermissionDeniedError),
        # Dono de outro tenant, pelo path do tenant alheio.
        (_DONO_B, _TENANT, _U1, TenantNotVisibleError),
        # Dono do próprio tenant mirando unidade alheia: o par é incoerente.
        (_DONO_A, _TENANT, _UB, TenantNotVisibleError),
        # Unidade inexistente: a mesma faixa 403 da não visível.
        (_DONO_A, _TENANT, UnitId("fantasma"), UnitNotVisibleError),
    ],
)
def test_quem_nao_pode_nao_altera(
    ator: UserId, restaurante: RestaurantId, unidade: UnitId, erro: type[Exception]
) -> None:
    use_case, units = _com_autorizador_real()

    with pytest.raises(erro):
        use_case.execute(_command(actor=ator, restaurant=restaurante, unit=unidade))

    assert {u.timezone for u in units.units.values()} == {"America/Sao_Paulo"}


def test_a_recusa_de_acesso_vem_antes_da_chave_invalida() -> None:
    """Dono de outro tenant com chave inválida recebe a recusa de acesso, não 422."""
    use_case, _ = _com_autorizador_real()

    with pytest.raises(TenantNotVisibleError):
        use_case.execute(_command("Lua/Base", actor=_DONO_B))
