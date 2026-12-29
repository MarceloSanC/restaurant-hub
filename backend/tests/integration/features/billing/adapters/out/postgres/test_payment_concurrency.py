"""O mesmo pagamento marcado duas vezes ao mesmo tempo é um só — com threads no Postgres.

O `settle` de cada thread **espera a outra chegar**: sem o lock, as duas leriam a assinatura
sem pagamento. Com o lock a segunda não chega a `settle`, a espera estoura o prazo e a primeira
segue; é a prova de que as decisões não se sobrepõem.
"""

import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import Engine, func, select

from restaurant_hub.features.billing.adapters.out.postgres.subscription_repository import (
    PostgresSubscriptionRepository,
)
from restaurant_hub.features.billing.adapters.out.postgres.tables import subscription_payments
from restaurant_hub.features.billing.domain.entities.payment import Payment
from restaurant_hub.features.billing.domain.entities.subscription import (
    Settlement,
    Subscription,
)
from restaurant_hub.features.billing.domain.value_objects.identifiers import TenantId
from tests.contract.features.billing.support import HOJE, T1, T2, settling

pytestmark = pytest.mark.integration


def _dois(
    engine: Engine, alvos: tuple[TenantId, TenantId], antes: Callable[[], None]
) -> list[Settlement]:
    repository = PostgresSubscriptionRepository(engine)

    def settle(subscription: Subscription, recorded: Payment | None) -> Settlement:
        antes()
        return settling(HOJE)(subscription, recorded)

    with ThreadPoolExecutor(2) as pool:
        futuros = [pool.submit(repository.record_payment, alvo, HOJE, settle) for alvo in alvos]
        return [futuro.result(timeout=30) for futuro in futuros]


def test_dois_pedidos_iguais_ao_mesmo_tempo_gravam_um_pagamento(banco_limpo: Engine) -> None:
    encontro = threading.Barrier(2)
    sobrepostas: list[bool] = []

    def espera_a_outra() -> None:
        try:
            encontro.wait(timeout=0.5)
            sobrepostas.append(True)
        except threading.BrokenBarrierError:
            sobrepostas.append(False)

    resultados = _dois(banco_limpo, (T1, T1), espera_a_outra)

    assert sobrepostas == [False, False]
    assert sorted(r.already_recorded for r in resultados) == [False, True]
    assert resultados[0].subscription == resultados[1].subscription
    with banco_limpo.connect() as conexao:
        total = select(func.count()).select_from(subscription_payments)
        assert conexao.execute(total).scalar_one() == 1


def test_restaurantes_diferentes_nao_fazem_fila(banco_limpo: Engine) -> None:
    """O lock é do restaurante: o segundo decide enquanto o primeiro ainda decide."""
    encontro = threading.Barrier(2)

    resultados = _dois(banco_limpo, (T1, T2), lambda: _espera(encontro))

    assert [r.already_recorded for r in resultados] == [False, False]


def _espera(encontro: threading.Barrier) -> None:
    encontro.wait(timeout=10)
