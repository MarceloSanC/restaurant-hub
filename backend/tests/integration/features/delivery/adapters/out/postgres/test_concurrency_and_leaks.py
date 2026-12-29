"""O que o fake não prova: a corrida entre duas conexões e a falha sem o dado do cliente."""

import logging
import traceback
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from time import monotonic, sleep

import pytest
from sqlalchemy import Engine, text

from restaurant_hub.features.delivery.adapters.out.postgres.courier_repository import (
    PostgresCourierRepository,
)
from restaurant_hub.features.delivery.adapters.out.postgres.delivery_repository import (
    PostgresDeliveryRepository,
)
from restaurant_hub.features.delivery.adapters.out.postgres.storage_errors import (
    DeliveryStorageError,
)
from restaurant_hub.features.delivery.adapters.out.postgres.tables import deliveries
from restaurant_hub.features.delivery.application.errors import DeliveryVersionConflictError
from restaurant_hub.features.delivery.domain.entities.delivery import Delivery
from restaurant_hub.features.delivery.domain.value_objects.delivery_status import (
    DeliveryStatus,
    NotDeliveredReason,
)
from restaurant_hub.features.delivery.domain.value_objects.identifiers import DeliveryId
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


def _outcome(repository: PostgresDeliveryRepository, changed: Delivery) -> str:
    try:
        repository.update(changed)
    except DeliveryVersionConflictError:
        return "conflict"
    return "written"


def test_de_duas_mudancas_simultaneas_uma_grava(banco_limpo: Engine) -> None:
    PostgresCourierRepository(banco_limpo).add(courier())
    repository = PostgresDeliveryRepository(banco_limpo)
    repository.add(delivery())
    changes = (
        delivery().dispatch(courier(), LEFT),
        delivery().fail(NotDeliveredReason.CANCELLED, ENDED),
    )
    barrier = Barrier(len(changes), timeout=_TIMEOUT)

    def change(changed: Delivery) -> str:
        barrier.wait()
        return _outcome(repository, changed)

    with ThreadPoolExecutor(len(changes)) as pool:
        outcomes = list(pool.map(change, changes))

    assert sorted(outcomes) == ["conflict", "written"]
    stored = repository.find_by_id(T1, U1, DeliveryId("d1"))
    assert stored is not None
    assert stored.version == delivery().version + 1
    assert stored.status is changes[outcomes.index("written")].status


def test_envios_simultaneos_com_a_mesma_chave_criam_um_so(banco_limpo: Engine) -> None:
    """L-CO4 e L-DE6: quem perde a corrida recebe o que o outro gravou."""
    couriers = PostgresCourierRepository(banco_limpo)
    repository = PostgresDeliveryRepository(banco_limpo)
    senders = 6
    barrier = Barrier(senders, timeout=_TIMEOUT)

    def send(number: int) -> tuple[str, str]:
        barrier.wait()
        return (
            couriers.add(courier(f"c{number}"), "k1").id,
            repository.add(delivery(f"d{number}"), "k1").id,
        )

    with ThreadPoolExecutor(senders) as pool:
        answers = set(pool.map(send, range(senders)))

    ((courier_id, delivery_id),) = answers
    with banco_limpo.connect() as connection:
        assert connection.scalars(text("SELECT id FROM couriers")).all() == [courier_id]
        assert connection.scalars(text("SELECT id FROM deliveries")).all() == [delivery_id]


def test_quem_espera_o_lock_rele_a_versao_e_perde(banco_limpo: Engine) -> None:
    """A corrida sem sorte: a segunda mudança já está esperando quando a primeira confirma."""
    repository = PostgresDeliveryRepository(banco_limpo)
    repository.add(delivery())

    with ThreadPoolExecutor(1) as pool:
        with banco_limpo.begin() as first:
            first.execute(deliveries.update().values(note="primeira", version=2))
            waiting = pool.submit(
                _outcome, repository, delivery().fail(NotDeliveredReason.OTHER, ENDED)
            )
            _wait_for_blocked_update(banco_limpo)
        assert waiting.result(_TIMEOUT) == "conflict"

    stored = repository.find_by_id(T1, U1, DeliveryId("d1"))
    assert stored is not None
    assert (stored.note, stored.status) == ("primeira", DeliveryStatus.PENDING)


def _wait_for_blocked_update(engine: Engine) -> None:
    limit = monotonic() + _TIMEOUT
    while monotonic() < limit:
        with engine.connect() as connection:
            blocked = connection.execute(
                text(
                    "SELECT count(*) FROM pg_stat_activity WHERE datname = current_database() "
                    "AND wait_event_type = 'Lock' AND query LIKE 'UPDATE deliveries%'"
                )
            ).scalar_one()
        if blocked:
            return
        sleep(0.02)
    raise AssertionError("a segunda gravação não chegou a esperar o lock")


_PERSONAL = ("Maria Souza", "Rua das Flores", "98888-7777", "Portão azul")


def test_a_recusa_do_banco_nao_mostra_o_cliente(
    database_url: str, banco_limpo: Engine, caplog: pytest.LogCaptureFixture
) -> None:
    """L-DE5 — com o engine de produção, a `CHECK` violada some da mensagem, da cadeia e do log."""
    assert banco_limpo is not None
    engine = build_engine(database_url)
    broken = delivery()
    object.__setattr__(broken, "version", 0)
    try:
        with caplog.at_level(logging.DEBUG), pytest.raises(DeliveryStorageError) as excinfo:
            PostgresDeliveryRepository(engine).add(broken)
        logging.getLogger("t").error("falhou", exc_info=excinfo.value)
    finally:
        engine.dispose()

    error = excinfo.value
    assert "ck_deliveries_version_positive" in str(error)
    assert (error.__cause__, error.__context__) == (None, None)
    shown = "".join(traceback.format_exception(error)) + caplog.text
    for personal in _PERSONAL:
        assert personal not in shown
