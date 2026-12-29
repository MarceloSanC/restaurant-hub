"""O cliente na mesa, sem login (Stage 11.4, ADR 11.4.0001): o que o código da mesa permite."""

import dataclasses
from decimal import Decimal
from typing import Any

import pytest

from restaurant_hub.features.ordering.application.dtos.commands import (
    OrderLine,
    PlaceCustomerOrderCommand,
    RotateTableCodeCommand,
    TableCredential,
)
from restaurant_hub.features.ordering.application.dtos.queries import (
    GetCustomerMenuQuery,
    GetCustomerOrdersQuery,
)
from restaurant_hub.features.ordering.application.dtos.results import (
    CustomerMenuResult,
    CustomerOrderResult,
    CustomerOrdersResult,
)
from restaurant_hub.features.ordering.application.errors import (
    OrderRequestReusedError,
    ProductNotOnMenuError,
    ProductSoldOutError,
    TableNotAvailableError,
    TableOrderingPausedError,
    TooManyRequestsError,
)
from restaurant_hub.features.ordering.domain.entities.dining_table import DiningTable
from restaurant_hub.features.ordering.domain.entities.order import Order
from restaurant_hub.features.ordering.domain.entities.table_service import TableService
from restaurant_hub.features.ordering.domain.exceptions.errors import (
    InvalidOrderItemError,
    TableServiceClosedError,
)
from restaurant_hub.features.ordering.domain.value_objects.identifiers import (
    DiningTableId,
    OrderId,
    TableServiceId,
    TenantId,
)
from restaurant_hub.features.ordering.domain.value_objects.order_author import OrderAuthor
from restaurant_hub.features.ordering.domain.value_objects.order_status import OrderStatus
from restaurant_hub.features.ordering.domain.value_objects.table_code import TableCode
from tests.fakes.features.ordering.in_memory_order_repository import InMemoryOrderRepository
from tests.fakes.shared.fake_request_limiter import RETRY_AFTER
from tests.unit.features.ordering.application.support import (
    BUSY,
    FREE,
    LIMITS,
    NOW,
    O1,
    OFF,
    S1,
    T1,
    U1,
    World,
    line,
    seed_code,
)

pytestmark = pytest.mark.unit

T2 = TenantId("t2")


@pytest.fixture
def world() -> World:
    return World()


def _credential(table: str = BUSY, origin: str = "10.0.0.1") -> TableCredential:
    return TableCredential(seed_code(table).value, origin)


def _menu(world: World, credential: TableCredential | None = None) -> CustomerMenuResult:
    query = GetCustomerMenuQuery(credential or _credential())
    result: CustomerMenuResult = world.run("get_customer_menu", query)
    return result


def _orders(world: World, credential: TableCredential | None = None) -> CustomerOrdersResult:
    query = GetCustomerOrdersQuery(credential or _credential())
    result: CustomerOrdersResult = world.run("get_customer_orders", query)
    return result


def _place(
    world: World,
    *lines: OrderLine,
    key: str = "k1",
    visit: str = S1,
    credential: TableCredential | None = None,
) -> CustomerOrderResult:
    result: CustomerOrderResult = world.run(
        "place_customer_order",
        PlaceCustomerOrderCommand(
            credential or _credential(), TableServiceId(visit), key, lines or (line(),)
        ),
    )
    return result


def _next_party(world: World) -> TableServiceId:
    """A conta da mesa ocupada se encerra e outra pessoa se senta."""
    service = world.store.services[S1]
    world.store.services[S1] = dataclasses.replace(service, closed_by="bia", closed_at=NOW)
    new = TableServiceId("s2")
    world.store.services[new] = TableService(new, T1, U1, BUSY, "bia", NOW)
    return new


# --- o que o código permite ------------------------------------------------------------------


def test_o_cardapio_e_o_da_unidade_da_mesa_com_o_atendimento_aberto(world: World) -> None:
    world.menu.sell(T2, U1, "p7", "De outro restaurante", "1")
    world.menu.sell_out(T1, U1, "p2")

    shown = _menu(world)

    assert (shown.table_name, shown.visit_id) == ("2", S1)
    assert [(p.name, str(p.price), p.sold_out) for g in shown.groups for p in g.products] == [
        ("Moqueca", "89.90", False),
        ("Suco", "7.50", True),
    ]
    free = _menu(world, _credential(FREE))
    assert (free.table_name, free.visit_id, free.groups) == ("1", None, shown.groups)


def test_o_pedido_sai_em_nome_da_mesa_com_o_preco_do_cardapio(world: World) -> None:
    placed = _place(world, line(quantity=2, note="sem coentro"), line("p2"))

    assert [(i.name, str(i.unit_price), i.quantity, i.note) for i in placed.items] == [
        ("Moqueca", "89.90", 2, "sem coentro"),
        ("Suco", "7.50", 1, None),
    ]
    assert (placed.total, placed.status, placed.placed_at) == (Decimal("187.30"), "received", NOW)
    (stored,) = [order for order in world.store.orders.values() if order.id != O1]
    assert (stored.author, stored.request_key) == (OrderAuthor.table(), "k1")
    assert (stored.tenant_id, stored.unit_id, stored.table_id, stored.service_id) == (
        T1,
        U1,
        BUSY,
        S1,
    )


def test_acompanha_tambem_o_pedido_do_atendente_e_a_conta_sem_os_cancelados(world: World) -> None:
    _place(world, line("p2"))
    assert (len(_orders(world).orders), str(_orders(world).total)) == (2, "17.50")

    world.store.orders[O1] = world.store.orders[O1].move_to(OrderStatus.CANCELLED, by="ana", at=NOW)
    seen = _orders(world)

    assert (seen.table_name, seen.visit_id, str(seen.total)) == ("2", S1, "7.50")
    assert sorted(order.status for order in seen.orders) == ["cancelled", "received"]


def test_o_que_o_cliente_ve_nao_tem_dado_da_equipe_nem_id_interno() -> None:
    fields = {
        field.name
        for result in (CustomerMenuResult, CustomerOrdersResult, CustomerOrderResult)
        for field in dataclasses.fields(result)
    }

    assert fields == {
        "table_name",
        "visit_id",
        "groups",
        "orders",
        "total",
        "items",
        "placed_at",
        "status",
    }


# --- o código que não vale -------------------------------------------------------------------


def _refusal(world: World, credential: TableCredential) -> str:
    """A recusa das três, que tem de ser uma só."""
    calls: list[Any] = [_menu, _orders, lambda w, c: _place(w, credential=c)]
    said = set()
    for call in calls:
        with pytest.raises(TableNotAvailableError) as excinfo:
            call(world, credential)
        said.add(str(excinfo.value))
    (message,) = said
    return message


def test_codigo_inexistente_trocado_malformado_ou_desligado_dao_a_mesma_resposta(
    world: World,
) -> None:
    other = DiningTableId("m9")
    world.tables.add(DiningTable(other, T2, U1, "2", seed_code(other), active=True))
    rotated = _credential(FREE)
    world.run("rotate_table_code", RotateTableCodeCommand(world.actor, T1, U1, FREE))

    refusals = {
        _refusal(world, credential)
        for credential in (
            TableCredential(TableCode("n" * 22).value, "10.0.0.1"),
            rotated,
            _credential(OFF),
            _credential(other),  # o restaurante dela está com o módulo desligado
            TableCredential("", "10.0.0.1"),
            TableCredential("curto", "10.0.0.1"),
            TableCredential("ç" * 22, "10.0.0.1"),
        )
    }

    assert len(refusals) == 1


def test_desligar_o_modulo_fecha_e_religar_abre(world: World) -> None:
    world.modules.enabled.clear()
    _refusal(world, _credential())
    assert set(world.store.orders) == {O1}

    world.modules.enabled.add(T1)
    assert _menu(world).visit_id == S1


def test_o_restaurante_que_so_consulta_mostra_o_cardapio_e_nao_recebe_pedido(world: World) -> None:
    """ADR 13.4.0001: a recusa não fala da assinatura, e não grava nada."""
    world.permit.read_only.add(T1)

    assert _menu(world).visit_id == S1
    assert len(_orders(world).orders) == 1
    with pytest.raises(TableOrderingPausedError) as refusal:
        _place(world)
    assert "assinatura" not in str(refusal.value)
    assert set(world.store.orders) == {O1}

    world.permit.read_only.clear()
    _place(world)
    assert len(world.store.orders) == 2  # noqa: PLR2004 — o de antes e o de agora


def test_a_troca_do_codigo_nao_encerra_o_atendimento(world: World) -> None:
    _place(world)
    rotated = world.run("rotate_table_code", RotateTableCodeCommand(world.actor, T1, U1, BUSY))

    _refusal(world, _credential())
    seen = _orders(world, TableCredential(rotated.code, "10.0.0.1"))
    assert (seen.visit_id, len(seen.orders)) == (S1, 2)


def test_a_credencial_e_a_observacao_nao_aparecem_no_repr(world: World) -> None:
    credential = _credential()
    command = PlaceCustomerOrderCommand(credential, S1, "k1", (line(note="alergia"),))
    _place(world, line(note="alergia"))
    assert "alergia" not in repr(command) + repr(world.store.orders)

    for shown in (repr(credential), repr(command), str(GetCustomerMenuQuery(credential))):
        assert credential.code not in shown
        assert credential.origin not in shown


# --- o atendimento ---------------------------------------------------------------------------


def test_o_atendimento_seguinte_nao_ve_os_pedidos_do_anterior(world: World) -> None:
    _place(world)
    new = _next_party(world)

    seen = _orders(world)

    assert (seen.visit_id, seen.orders, str(seen.total)) == (new, (), "0.00")


def test_so_se_pede_no_atendimento_aberto_que_o_cliente_viu(world: World) -> None:
    for credential, visit in ((_credential(FREE), S1), (_credential(), "outro"), (None, "")):
        with pytest.raises(TableServiceClosedError):
            _place(world, visit=visit, credential=credential)

    new = _next_party(world)
    with pytest.raises(TableServiceClosedError):
        _place(world, visit=S1)
    assert set(world.store.orders) == {O1}

    assert _place(world, visit=new).status == "received"


def test_o_atendimento_que_se_encerra_no_meio_recusa_o_pedido(world: World) -> None:
    class _Closing(InMemoryOrderRepository):
        """A conta se encerra entre a leitura do cardápio e a gravação."""

        def place(self, *args: Any, **kwargs: Any) -> Order:  # noqa: ANN401
            _next_party(world)
            return super().place(*args, **kwargs)

    world.orders = _Closing(world.store)

    with pytest.raises(TableServiceClosedError):
        _place(world)
    assert set(world.store.orders) == {O1}


# --- o pedido --------------------------------------------------------------------------------


def test_fora_do_cardapio_esgotado_ou_invalido_nao_grava_nada(world: World) -> None:
    world.menu.sell_out(T1, U1, "p2")
    for bad, refusal in (
        (line("x"), ProductNotOnMenuError),
        (line("p2"), ProductSoldOutError),
        (line(quantity=0), InvalidOrderItemError),
    ):
        with pytest.raises(refusal):
            _place(world, line(), bad)
    assert set(world.store.orders) == {O1}


def test_repetir_o_envio_devolve_o_mesmo_pedido_ate_com_o_cardapio_mudado(world: World) -> None:
    first = _place(world, line(quantity=2))
    world.menu.sell(T1, U1, "p1", "Outra moqueca", "1", sold_out=True)

    assert _place(world, line(quantity=2)) == first
    assert len(world.store.orders) == 2  # noqa: PLR2004

    world.menu.sell(T1, U1, "p1", "Moqueca", "89.90")
    _place(world, line(quantity=2), key="k2")
    assert len(world.store.orders) == 3  # noqa: PLR2004


@pytest.mark.parametrize(
    "changed",
    [
        (line("p2", 2, "x"),),
        (line("p1", 3, "x"),),
        (line("p1", 2, "y"),),
        (line("p1", 2, "x"), line("p2")),
    ],
    ids=["produto", "quantidade", "observacao", "item-a-mais"],
)
def test_a_mesma_chave_com_outro_conteudo_e_recusada(
    world: World, changed: tuple[OrderLine, ...]
) -> None:
    _place(world, line("p1", 2, "x"))

    with pytest.raises(OrderRequestReusedError):
        _place(world, *changed)
    assert len(world.store.orders) == 2  # noqa: PLR2004


def test_dois_envios_iguais_ao_mesmo_tempo_gravam_um_so(world: World) -> None:
    class _Raced(InMemoryOrderRepository):
        """O envio gêmeo entra depois da busca pela chave e antes desta gravação."""

        def place(self, *args: Any, **kwargs: Any) -> Order:  # noqa: ANN401
            twin = world.store.services[S1].place_order(
                OrderId("gemeo"),
                author=OrderAuthor.table(),
                items=world.store.orders[O1].items,
                at=NOW,
                request_key="k1",
            )
            world.store.orders[twin.id] = twin
            return super().place(*args, **kwargs)

    world.menu.sell(T1, U1, "p9", "Água", "5.00")
    world.orders = _Raced(world.store)

    placed = _place(world, line("p9", 2))

    assert str(placed.total) == "10.00"
    assert set(world.store.orders) == {O1, "gemeo"}


# --- o limite do minuto ----------------------------------------------------------------------


def test_esgotar_o_limite_com_codigo_inventado_nao_para_a_mesa_da_mesma_origem(
    world: World,
) -> None:
    """Issue #440: o wi-fi do restaurante é uma origem só."""
    for number in range(LIMITS.refused_per_origin):
        with pytest.raises(TableNotAvailableError):
            _menu(world, TableCredential(f"sorteado-{number}".ljust(22, "x"), "10.0.0.9"))
    with pytest.raises(TooManyRequestsError) as excinfo:
        _menu(world, TableCredential("sorteado" * 3, "10.0.0.9"))
    assert excinfo.value.retry_after == RETRY_AFTER

    assert _menu(world, _credential(origin="10.0.0.9")).visit_id == S1
    _place(world, credential=_credential(origin="10.0.0.9"))
    # A contagem é da origem: nenhum código inventado cria a dele.
    assert set(world.limiter.hits) == {
        "refused:10.0.0.9",
        "origin:10.0.0.9",
        f"table:{BUSY}",
        f"orders:{BUSY}",
    }
    # E a origem vizinha ainda ouve o "não" de sempre.
    with pytest.raises(TableNotAvailableError):
        _menu(world, TableCredential("sorteado" * 3, "10.0.0.8"))


@pytest.mark.parametrize("spent", [False, True])
def test_mesa_fora_de_uso_e_codigo_inexistente_recebem_a_mesma_resposta(
    world: World, spent: bool
) -> None:
    """Antes e depois de gasto o limite das recusas, que é um só para os dois."""
    if spent:
        world.limiter.hits["refused:10.0.0.1"] = LIMITS.refused_per_origin
    expected = TooManyRequestsError if spent else TableNotAvailableError

    for credential in (_credential(OFF), TableCredential("sorteado" * 3, "10.0.0.1")):
        with pytest.raises(expected):
            _menu(world, credential)
    world.modules.enabled.clear()
    with pytest.raises(expected):
        _menu(world)

    assert set(world.limiter.hits) == {"refused:10.0.0.1"}


def test_a_origem_com_codigo_que_vale_tem_o_limite_dela(world: World) -> None:
    for number in range(LIMITS.per_origin):
        _orders(world, _credential((BUSY, FREE)[number % 2], origin="10.0.0.9"))
    with pytest.raises(TooManyRequestsError):
        _orders(world, _credential(origin="10.0.0.9"))
    assert _menu(world).visit_id == S1


def test_a_mesa_que_passou_do_limite_nao_gasta_o_da_origem(world: World) -> None:
    for _ in range(LIMITS.per_table):
        _orders(world)
    for _ in range(LIMITS.per_origin):
        with pytest.raises(TooManyRequestsError):
            _orders(world)

    _orders(world, _credential(FREE))


def test_a_mesa_e_contada_somando_as_origens_e_nao_afeta_a_vizinha(world: World) -> None:
    for number in range(LIMITS.per_table):
        _orders(world, _credential(origin=f"10.0.1.{number}"))
    with pytest.raises(TooManyRequestsError):
        _orders(world, _credential(origin="10.0.2.1"))
    _orders(world, _credential(FREE, origin="10.0.2.1"))

    world.limiter.reset()
    _orders(world)


def test_o_limite_de_pedidos_e_menor_e_nao_impede_acompanhar(world: World) -> None:
    for number in range(LIMITS.orders_per_table):
        _place(world, key=f"k{number}")
    with pytest.raises(TooManyRequestsError):
        _place(world, key="mais um")

    assert len(_orders(world).orders) == LIMITS.orders_per_table + 1
