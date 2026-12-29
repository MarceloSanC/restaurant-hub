"""As leis L-PO1, L-PO3 e L-PO5 com duas conexões e com a recusa do banco (Stage 12.5)."""

import logging
import traceback
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from time import monotonic, sleep

import pytest
from sqlalchemy import Engine, func, select, text

from restaurant_hub.features.delivery.adapters.out.postgres.courier_repository import (
    PostgresCourierRepository,
)
from restaurant_hub.features.delivery.adapters.out.postgres.delivery_repository import (
    PostgresDeliveryRepository,
)
from restaurant_hub.features.delivery.adapters.out.postgres.pos_order_repository import (
    PostgresPosOrderRepository,
    import_lock_statement,
)
from restaurant_hub.features.delivery.adapters.out.postgres.storage_errors import (
    DeliveryStorageError,
)
from restaurant_hub.features.delivery.adapters.out.postgres.tables import (
    deliveries,
    delivery_pos_orders,
)
from restaurant_hub.features.delivery.application.ports.out.pos_order_repository import (
    ArrivedOrder,
    ImportOutcome,
)
from restaurant_hub.features.delivery.domain.entities.delivery import Delivery
from restaurant_hub.features.delivery.domain.value_objects.delivery_status import (
    DeliveryStatus,
    NotDeliveredReason,
)
from restaurant_hub.shared.infrastructure.database.connection import build_engine
from tests.unit.features.delivery.domain.support import (
    ENDED,
    LEFT,
    T1,
    U1,
    courier,
    delivery,
)

pytestmark = pytest.mark.integration

_TIMEOUT = 10.0


def _cancel(found: Delivery) -> Delivery | None:
    if found.status is not DeliveryStatus.PENDING:
        return None
    return found.fail(NotDeliveredReason.CANCELLED, ENDED)


def _wait_for_locks(engine: Engine, expected: int) -> None:
    limit = monotonic() + _TIMEOUT
    while monotonic() < limit:
        with engine.connect() as connection:
            blocked = connection.scalar(
                text(
                    "SELECT count(*) FROM pg_stat_activity WHERE datname = current_database() "
                    "AND wait_event_type = 'Lock'"
                )
            )
        if blocked == expected:
            return
        sleep(0.02)
    raise AssertionError("a importação não esperou")


def test_duas_importacoes_simultaneas_do_mesmo_pedido_deixam_uma_entrega(
    banco_limpo: Engine,
) -> None:
    orders = PostgresPosOrderRepository(banco_limpo)

    def importing(id_: str) -> Callable[[], ImportOutcome]:
        arrived = [ArrivedOrder("p1", delivery(id_))]
        return lambda: orders.apply_import(T1, U1, arrived, (), _cancel)

    with ThreadPoolExecutor(2) as pool:
        with banco_limpo.begin() as holder:
            holder.execute(import_lock_statement(T1, U1))
            futures = [pool.submit(importing(id_)) for id_ in ("d1", "d2")]
            _wait_for_locks(banco_limpo, len(futures))
        outcomes = [future.result(_TIMEOUT) for future in futures]

    (won,) = [item.id for outcome in outcomes for item in outcome.imported]
    with banco_limpo.connect() as connection:
        assert connection.scalars(select(deliveries.c.id)).all() == [won]
        assert connection.scalars(select(delivery_pos_orders.c.delivery_id)).all() == [won]


def test_o_cancelamento_que_espera_o_despacho_ve_que_ela_saiu(banco_limpo: Engine) -> None:
    """Sem a trava por linha, a venda cancelada encerraria uma entrega que já está na rua."""
    PostgresCourierRepository(banco_limpo).add(courier())
    orders = PostgresPosOrderRepository(banco_limpo)
    orders.apply_import(T1, U1, [ArrivedOrder("p1", delivery())], (), _cancel)
    left = delivery().dispatch(courier(), LEFT)

    with ThreadPoolExecutor(1) as pool:
        with banco_limpo.begin() as leaving:
            leaving.execute(
                deliveries.update().values(
                    status=left.status.value,
                    courier_id=left.courier_id,
                    dispatched_at=left.dispatched_at,
                    version=left.version,
                )
            )
            waiting = pool.submit(orders.apply_import, T1, U1, (), ("p1",), _cancel)
            _wait_for_locks(banco_limpo, 1)
        outcome = waiting.result(_TIMEOUT)

    assert (outcome.cancelled, [item.status for item in outcome.untouched]) == (
        (),
        [DeliveryStatus.EN_ROUTE],
    )
    stored = PostgresDeliveryRepository(banco_limpo).find_by_id(T1, U1, left.id)
    assert stored is not None
    assert (stored.status, stored.version) == (DeliveryStatus.EN_ROUTE, left.version)


def test_l_po5_a_recusa_do_banco_desfaz_tudo_e_nao_mostra_o_cliente(
    database_url: str, banco_limpo: Engine, caplog: pytest.LogCaptureFixture
) -> None:
    engine = build_engine(database_url)
    broken = delivery("d2")
    object.__setattr__(broken, "version", 0)
    arrived = [ArrivedOrder("p1", delivery("d1")), ArrivedOrder("p2", broken)]
    try:
        with caplog.at_level(logging.DEBUG), pytest.raises(DeliveryStorageError) as raised:
            PostgresPosOrderRepository(engine).apply_import(T1, U1, arrived, (), _cancel)
    finally:
        engine.dispose()

    shown = "".join(traceback.format_exception(raised.value)) + caplog.text
    for personal in ("Maria Souza", "Rua das Flores", "98888-7777", "Portão azul"):
        assert personal not in shown
    with banco_limpo.connect() as connection:
        assert connection.scalar(select(func.count()).select_from(deliveries)) == 0
