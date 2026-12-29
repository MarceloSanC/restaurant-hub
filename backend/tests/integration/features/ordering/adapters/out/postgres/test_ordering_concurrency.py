"""O que duas pessoas fazem ao mesmo tempo, com threads no Postgres (ADR 11.2.0001).

O `decide` da primeira **para no meio** da transação e só segue quando a segunda está esperando um
lock no banco: é a prova de que ela espera, e não de que chegou depois.
"""

import threading
import time
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor

import pytest
from sqlalchemy import Engine, text

from restaurant_hub.features.ordering.application.errors import (
    OrderVersionConflictError,
    TableAlreadyOpenError,
)
from restaurant_hub.features.ordering.domain.entities.dining_table import DiningTable
from restaurant_hub.features.ordering.domain.entities.order import Order
from restaurant_hub.features.ordering.domain.entities.table_service import TableService
from restaurant_hub.features.ordering.domain.exceptions.errors import (
    InactiveTableError,
    PendingOrdersError,
    TableOccupiedError,
    TableServiceClosedError,
)
from restaurant_hub.features.ordering.domain.value_objects.identifiers import TableServiceId
from restaurant_hub.features.ordering.domain.value_objects.order_status import OrderStatus
from tests.contract.features.ordering.conftest import World, postgres_world
from tests.contract.features.ordering.support import (
    M1,
    NOW,
    O1,
    S1,
    T1,
    U1,
    close_service,
    open_service,
    place,
    table,
)

pytestmark = pytest.mark.integration

_PRAZO = 15.0
_ESPERANDO = text(
    "SELECT count(*) FROM pg_stat_activity "
    "WHERE datname = current_database() AND wait_event_type = 'Lock'"
)


@pytest.fixture
def world(banco_limpo: Engine) -> World:
    mundo = postgres_world(banco_limpo)
    mundo.tables.add(table("m1"))
    return mundo


class _Corrida:
    """Segura a primeira transação aberta até a segunda bater no lock dela."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine
        self._dentro = threading.Event()

    def pausa(self) -> None:
        """Chamado pelo `decide` da primeira."""
        self._dentro.set()
        limite = time.monotonic() + _PRAZO
        while time.monotonic() < limite:
            with self._engine.connect() as conexao:
                if conexao.execute(_ESPERANDO).scalar_one() > 0:
                    return
            time.sleep(0.02)
        raise AssertionError("a segunda transação não esperou pela primeira")

    def corre(
        self, primeira: Callable[[], object], segunda: Callable[[], object]
    ) -> BaseException | None:
        """Roda as duas; a primeira tem de passar, e volta o que a segunda levantou."""
        with ThreadPoolExecutor(2) as pool:
            uma: Future[object] = pool.submit(primeira)
            assert self._dentro.wait(_PRAZO)
            outra: Future[object] = pool.submit(segunda)
            uma.result(timeout=2 * _PRAZO)
            return outra.exception(timeout=2 * _PRAZO)


def test_duas_pessoas_abrindo_a_mesma_mesa(world: World, banco_limpo: Engine) -> None:
    corrida = _Corrida(banco_limpo)

    def abre(mesa: DiningTable) -> TableService:
        corrida.pausa()
        return mesa.open_service(S1, by="ana", at=NOW)

    recusa = corrida.corre(
        lambda: world.services.open(T1, U1, M1, abre), lambda: open_service(world, "s2")
    )

    assert isinstance(recusa, TableAlreadyOpenError)
    assert [s.id for s in world.services.list_open(T1, U1)] == ["s1"]


def test_muitas_aberturas_simultaneas_deixam_uma(world: World) -> None:
    largada = threading.Barrier(8)

    def tenta(numero: int) -> bool:
        largada.wait(timeout=_PRAZO)
        try:
            open_service(world, f"s{numero}")
        except TableAlreadyOpenError:
            return False
        return True

    with ThreadPoolExecutor(8) as pool:
        abriram = list(pool.map(tenta, range(8)))

    assert abriram.count(True) == 1
    assert len(world.services.list_open(T1, U1)) == 1


def test_a_mesa_nao_se_desativa_enquanto_alguem_a_abre(world: World, banco_limpo: Engine) -> None:
    corrida = _Corrida(banco_limpo)

    def abre(mesa: DiningTable) -> TableService:
        corrida.pausa()
        return mesa.open_service(S1, by="ana", at=NOW)

    recusa = corrida.corre(
        lambda: world.services.open(T1, U1, M1, abre),
        lambda: world.tables.change(
            T1, U1, M1, lambda mesa, ocupada: mesa.edit(name=None, active=False, occupied=ocupada)
        ),
    )

    assert isinstance(recusa, TableOccupiedError)


def test_a_mesa_nao_se_abre_enquanto_alguem_a_desativa(world: World, banco_limpo: Engine) -> None:
    corrida = _Corrida(banco_limpo)

    def desativa(mesa: DiningTable, ocupada: bool) -> DiningTable:
        corrida.pausa()
        return mesa.edit(name=None, active=False, occupied=ocupada)

    recusa = corrida.corre(
        lambda: world.tables.change(T1, U1, M1, desativa), lambda: open_service(world)
    )

    assert isinstance(recusa, InactiveTableError)
    assert world.services.list_open(T1, U1) == ()


def test_o_pedido_nao_entra_num_atendimento_que_esta_sendo_encerrado(
    world: World, banco_limpo: Engine
) -> None:
    open_service(world)
    corrida = _Corrida(banco_limpo)

    def encerra(service: TableService, pendentes: int) -> TableService:
        corrida.pausa()
        return service.close(by="bia", at=NOW, pending_orders=pendentes)

    recusa = corrida.corre(lambda: world.services.close(T1, U1, S1, encerra), lambda: place(world))

    assert isinstance(recusa, TableServiceClosedError)
    assert world.orders.list_pending(T1, U1) == ()


def test_o_encerramento_espera_e_conta_o_pedido_que_estava_entrando(
    world: World, banco_limpo: Engine
) -> None:
    modelo = _pedido_modelo(world)
    corrida = _Corrida(banco_limpo)

    def lanca(service: TableService) -> Order:
        corrida.pausa()
        return service.place_order(O1, author=modelo.author, items=modelo.items, at=NOW)

    recusa = corrida.corre(
        lambda: world.orders.place(T1, U1, S1, lanca), lambda: close_service(world)
    )

    assert isinstance(recusa, PendingOrdersError)
    assert recusa.pending == 1


def _pedido_modelo(world: World) -> Order:
    """Abre `s1` e devolve um pedido já cancelado nele, de onde copiar autor e itens."""
    open_service(world)
    modelo = place(world, "modelo")
    world.orders.update_status(modelo.move_to(OrderStatus.CANCELLED, by="ana", at=NOW))
    return modelo


def test_de_duas_mudancas_do_mesmo_pedido_uma_grava(world: World) -> None:
    open_service(world)
    pedido = place(world)
    alvos = [OrderStatus.PREPARING, OrderStatus.CANCELLED] * 4
    largada = threading.Barrier(len(alvos))

    def muda(alvo: OrderStatus) -> OrderStatus | None:
        mudado = pedido.move_to(alvo, by="caio", at=NOW)
        largada.wait(timeout=_PRAZO)
        try:
            world.orders.update_status(mudado)
        except OrderVersionConflictError:
            return None
        return alvo

    with ThreadPoolExecutor(len(alvos)) as pool:
        gravados = [alvo for alvo in pool.map(muda, alvos) if alvo is not None]

    lido = world.orders.find_by_id(T1, U1, O1)
    assert lido is not None
    assert gravados == [lido.status]
    assert lido.version == 2  # noqa: PLR2004


def test_o_envio_repetido_espera_o_primeiro_e_devolve_o_pedido_dele(
    world: World, banco_limpo: Engine
) -> None:
    modelo = _pedido_modelo(world)
    corrida = _Corrida(banco_limpo)
    repetidos: list[Order] = []

    def lanca(service: TableService) -> Order:
        corrida.pausa()
        return service.place_order(
            O1, author=modelo.author, items=modelo.items, at=NOW, request_key="k1"
        )

    recusa = corrida.corre(
        lambda: world.orders.place(T1, U1, S1, lanca),
        lambda: repetidos.append(place(world, "o2", request_key="k1")),
    )

    assert recusa is None
    assert [o.id for o in repetidos] == ["o1"]
    assert [o.id for o in world.orders.list_pending(T1, U1)] == ["o1"]


def test_mesas_diferentes_nao_esperam_uma_pela_outra(world: World) -> None:
    """O lock é da linha: com a mesa 1 presa no meio da abertura, a 2 abre."""
    world.tables.add(table("m2"))

    def abre(mesa: DiningTable) -> TableService:
        with ThreadPoolExecutor(1) as pool:
            pool.submit(open_service, world, "s2", "m2").result(timeout=_PRAZO)
        return mesa.open_service(TableServiceId("s1"), by="ana", at=NOW)

    world.services.open(T1, U1, M1, abre)

    assert {s.id for s in world.services.list_open(T1, U1)} == {"s1", "s2"}
