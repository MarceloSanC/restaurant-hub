"""O mesmo aviso ao mesmo tempo paga um período, com threads no Postgres (L-CH2, L-CH3)."""

import functools
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from sqlalchemy import Engine, create_engine, func, select

from restaurant_hub.features.billing.adapters.out.postgres.charge_repository import (
    PostgresChargeRepository,
)
from restaurant_hub.features.billing.adapters.out.postgres.subscription_repository import (
    PostgresSubscriptionRepository,
)
from restaurant_hub.features.billing.adapters.out.postgres.tables import subscription_payments
from restaurant_hub.features.billing.application.errors import ChargeInProgressError
from restaurant_hub.features.billing.application.ports.out.charge_repository import (
    ChargeSettlement,
)
from restaurant_hub.features.billing.domain.entities.charge import SubscriptionCharge
from restaurant_hub.features.billing.domain.entities.subscription import Settlement, Subscription
from restaurant_hub.features.billing.domain.value_objects.identifiers import TenantId
from restaurant_hub.features.billing.domain.value_objects.money import Money
from restaurant_hub.features.billing.domain.value_objects.payment_method import PaymentMethod
from tests.contract.features.billing.support import HOJE, T1, settling

pytestmark = pytest.mark.integration


def _cobranca(referencia: str, tenant: TenantId = T1) -> SubscriptionCharge:
    return SubscriptionCharge(
        reference=referencia,
        tenant_id=tenant,
        requested_by="dono-1",
        payer_reference="payer-1",
        method=PaymentMethod.PIX,
        amount=Money(Decimal("20.00")),
        due_on=date(2027, 2, 1),
        created_at=datetime(2027, 1, 31, tzinfo=UTC),
    )


def _pagamentos(engine: Engine) -> int:
    with engine.connect() as conexao:
        total = select(func.count()).select_from(subscription_payments)
        return int(conexao.execute(total).scalar_one())


def _junto(*tarefas: Callable[[], object]) -> list[object]:
    with ThreadPoolExecutor(len(tarefas)) as pool:
        return [f.result(timeout=30) for f in [pool.submit(tarefa) for tarefa in tarefas]]


def _decide_devagar(chamadas: list[None]) -> Callable[[Subscription], Settlement]:
    """Segura a decisão até a outra chegar — e com o lock ela não chega."""
    encontro = threading.Event()

    def decide(subscription: Subscription) -> Settlement:
        chamadas.append(None)
        if len(chamadas) > 1:
            encontro.set()
        encontro.wait(timeout=0.5)
        return settling(subscription.next_period(HOJE, grace_days=7).starts_on)(subscription, None)

    return decide


def test_o_mesmo_aviso_ao_mesmo_tempo_paga_um_periodo(banco_limpo: Engine) -> None:
    charges = PostgresChargeRepository(banco_limpo)
    charges.add(_cobranca("ref-1"))
    chamadas: list[None] = []
    decide = _decide_devagar(chamadas)

    resultados = _junto(*[lambda: charges.settle("ref-1", "pay-1", decide)] * 3)

    assert sorted(map(str, resultados)) == ["already_settled", "already_settled", "settled"]
    assert (len(chamadas), _pagamentos(banco_limpo)) == (1, 1)


def test_o_aviso_e_o_admin_ao_mesmo_tempo_pagam_dois_periodos(banco_limpo: Engine) -> None:
    """A decisão do aviso se faz sob o lock: ele vê o mês que o admin acabou de marcar."""
    charges = PostgresChargeRepository(banco_limpo)
    charges.add(_cobranca("ref-1"))
    dentro = threading.Event()

    def do_admin(subscription: Subscription, recorded: object) -> Settlement:
        dentro.set()
        threading.Event().wait(0.4)
        return settling(HOJE)(subscription, None)

    def do_aviso() -> ChargeSettlement:
        dentro.wait(timeout=10)
        return charges.settle("ref-1", "pay-1", _decide_devagar([None]))

    subscriptions = PostgresSubscriptionRepository(banco_limpo)
    _junto(lambda: subscriptions.record_payment(T1, HOJE, do_admin), do_aviso)

    paga = subscriptions.find_by_tenant(T1)
    assert (_pagamentos(banco_limpo), paga.paid_through) == (2, date(2027, 3, 30))


def test_o_aviso_nao_espera_o_pedido_que_conversa_com_o_provedor(banco_limpo: Engine) -> None:
    charges = PostgresChargeRepository(banco_limpo)
    charges.add(_cobranca("ref-1"))
    with charges.issuing(T1):
        (resultado,) = _junto(lambda: charges.settle("ref-1", "pay-1", _decide_devagar([None])))
        assert resultado is ChargeSettlement.SETTLED
        with pytest.raises(ChargeInProgressError):
            _junto(lambda: charges.issuing(T1).__enter__())


def test_pedidos_lentos_nao_esgotam_o_pool_da_api(database_url: str, banco_limpo: Engine) -> None:
    """Com uma conexão no pool, três restaurantes pedindo ao mesmo tempo ainda gravam."""
    del banco_limpo
    estreito = create_engine(database_url, pool_size=1, max_overflow=0, pool_timeout=5)
    charges = PostgresChargeRepository(estreito)
    todos_dentro = threading.Barrier(3)

    def pede(tenant: TenantId) -> bool:
        with charges.issuing(tenant):
            todos_dentro.wait(timeout=10)
            charges.add(_cobranca(f"ref-{tenant}", tenant))
            return charges.find_pending(tenant) is not None

    try:
        tenants = [TenantId(f"t{numero}") for numero in range(3)]
        assert _junto(*[functools.partial(pede, tenant) for tenant in tenants]) == [True] * 3
    finally:
        estreito.dispose()
