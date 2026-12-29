"""As chaves do PDV e a loja de cada unidade, sobre os fakes."""

from collections.abc import Callable
from datetime import timedelta

import pytest

from restaurant_hub.features.pos.application.dtos.commands import (
    DeletePosCredentialsCommand,
    LinkUnitShopCommand,
    SavePosCredentialsCommand,
    UnlinkUnitShopCommand,
)
from restaurant_hub.features.pos.application.dtos.queries import (
    ListPosShopsQuery,
    ReadPosConnectionQuery,
)
from restaurant_hub.features.pos.application.dtos.results import (
    PosConnectionResult,
    PosShopResult,
    ShopLinkResult,
)
from restaurant_hub.features.pos.application.errors import (
    CredentialEncryptionNotConfiguredError,
    PosConnectionMissingError,
    SalesFeedShopNotFoundError,
    ShopAlreadyLinkedError,
)
from restaurant_hub.features.pos.application.ports.out.shop_link_repository import ShopLink
from restaurant_hub.features.pos.domain.exceptions.errors import InvalidPosCredentialsError
from restaurant_hub.features.pos.domain.value_objects.pos_credentials import PosCredentials
from tests.contract.features.pos.support import D1, NOW, T1, U1, U2, sales_day, sold
from tests.fakes.features.pos.in_memory_pos_credential_repository import StoredCredentials
from tests.unit.features.pos.application.support import KEYS, World

pytestmark = pytest.mark.unit

_LINK = ShopLink(U1, "loja-1", "Centro", "ana", NOW)


@pytest.fixture
def world() -> World:
    return World()


def _run(world: World, name: str, request: object) -> object:
    result: object = world.use_cases()[name].execute(request)
    return result


def _connection(world: World) -> PosConnectionResult:
    result = _run(world, "read_pos_connection", ReadPosConnectionQuery(world.actor, T1))
    assert isinstance(result, PosConnectionResult)
    return result


def test_gravar_tira_os_espacos_e_guarda_autor_e_instante(world: World) -> None:
    world.clock.advance(timedelta(days=1))
    command = SavePosCredentialsCommand(world.actor, T1, " nova-chave\n", "\tnovo-segredo ")

    assert _run(world, "save_pos_credentials", command) is None
    assert world.credentials.stored == {
        T1: StoredCredentials(
            "k1", PosCredentials("nova-chave", "novo-segredo"), "ana", NOW + timedelta(days=1)
        )
    }
    assert "nova-chave" not in repr(command)
    assert "novo-segredo" not in repr(command)
    # Trocar a chave não fala com o PDV nem desfaz as ligações.
    assert world.feed.calls == []
    assert world.links.find_link(T1, U1) == _LINK


@pytest.mark.parametrize(("access", "secret"), [("  ", "s"), ("a", ""), ("a b", "s")])
def test_chave_sem_forma_de_chave_nao_substitui_a_que_havia(
    world: World, access: str, secret: str
) -> None:
    with pytest.raises(InvalidPosCredentialsError):
        _run(
            world,
            "save_pos_credentials",
            SavePosCredentialsCommand(world.actor, T1, access, secret),
        )
    assert world.credentials.find_credentials(T1) == KEYS


def test_sem_chave_de_cifragem_gravar_e_recusado(world: World) -> None:
    world.credentials.stored.clear()
    world.credentials.server_keys = ()

    with pytest.raises(CredentialEncryptionNotConfiguredError):
        _run(world, "save_pos_credentials", SavePosCredentialsCommand(world.actor, T1, "a", "s"))
    assert world.credentials.stored == {}


def test_a_situacao_diz_desde_quando_e_as_ligacoes_sem_abrir_a_chave(world: World) -> None:
    world.credentials.server_keys = ()
    link = ShopLinkResult(unit_id="u1", shop_id="loja-1", shop_name="Centro", linked_at=NOW)

    assert _connection(world) == PosConnectionResult(saved_at=NOW, links=(link,))
    assert world.feed.calls == []


def test_apagar_a_chave_deixa_a_venda_e_as_ligacoes(world: World) -> None:
    world.sales.replace_days(T1, U1, [sales_day(D1, sold("1"))])
    for _ in range(2):
        _run(world, "delete_pos_credentials", DeletePosCredentialsCommand(world.actor, T1))

    connection = _connection(world)
    assert connection.saved_at is None
    assert [link.shop_id for link in connection.links] == ["loja-1"]
    assert world.sales.find_day(T1, U1, D1) is not None


def test_as_lojas_vem_na_ordem_do_pdv(world: World) -> None:
    assert _run(world, "list_pos_shops", ListPosShopsQuery(world.actor, T1)) == (
        PosShopResult(shop_id="loja-1", name="Centro", active=True),
        PosShopResult(shop_id="loja-2", name="Praia", active=False),
    )


def test_ligar_grava_o_nome_da_loja_no_pdv_e_o_autor(world: World) -> None:
    world.clock.advance(timedelta(hours=1))
    at = NOW + timedelta(hours=1)

    result = _run(world, "link_unit_shop", LinkUnitShopCommand(world.actor, T1, U1, "loja-2"))

    assert result == ShopLinkResult("u1", "loja-2", "Praia", at)
    assert world.links.list_links(T1) == (ShopLink(U1, "loja-2", "Praia", "ana", at),)


def test_loja_fora_da_conta_ou_de_outra_unidade_nao_se_liga(world: World) -> None:
    world.links.save(T1, ShopLink(U2, "loja-2", "Praia", "ana", NOW))

    for shop_id, error in (
        ("loja-9", SalesFeedShopNotFoundError),
        ("loja-2", ShopAlreadyLinkedError),
    ):
        with pytest.raises(error):
            _run(world, "link_unit_shop", LinkUnitShopCommand(world.actor, T1, U1, shop_id))
    assert world.links.find_link(T1, U1) == _LINK


def test_desfazer_a_ligacao_deixa_a_venda(world: World) -> None:
    world.sales.replace_days(T1, U1, [sales_day(D1, sold("1"))])
    for _ in range(2):
        _run(world, "unlink_unit_shop", UnlinkUnitShopCommand(world.actor, T1, U1))

    assert world.links.list_links(T1) == ()
    assert world.sales.find_day(T1, U1, D1) is not None


@pytest.mark.parametrize(
    ("name", "request_of"),
    [
        ("list_pos_shops", lambda actor: ListPosShopsQuery(actor, T1)),
        ("link_unit_shop", lambda actor: LinkUnitShopCommand(actor, T1, U1, "loja-1")),
    ],
)
def test_sem_chaves_gravadas_o_pdv_nao_e_chamado(
    world: World, name: str, request_of: Callable[[object], object]
) -> None:
    world.credentials.delete(T1)

    with pytest.raises(PosConnectionMissingError):
        _run(world, name, request_of(world.actor))
    assert world.feed.calls == []
