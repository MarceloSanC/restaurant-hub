"""Os use cases e a fachada de billing, sobre os fakes."""

from dataclasses import replace
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest

from restaurant_hub.features.billing.application.dtos.queries import GetSubscriptionQuery
from restaurant_hub.features.billing.application.errors import RestaurantNotFoundError
from restaurant_hub.features.billing.application.facade import SubscriptionState
from restaurant_hub.features.billing.domain.entities.subscription import (
    Subscription,
    SubscriptionStatus,
)
from restaurant_hub.features.billing.domain.exceptions.errors import (
    InvalidMoneyError,
    InvalidReceiptError,
    NotTheNextPeriodError,
    PeriodAlreadyPaidError,
)
from restaurant_hub.features.billing.domain.value_objects.billing_calendar import BillingPeriod
from restaurant_hub.features.billing.domain.value_objects.identifiers import TenantId
from tests.unit.features.billing.application.support import HOJE, T1, T2, World

pytestmark = pytest.mark.unit


def test_restaurante_que_ja_existia_ve_o_teste_sem_prazo_e_quanto_custa() -> None:
    vista = World().seen()
    assert (vista.tenant_id, vista.restaurant_name) == ("t1", "Cantina")
    assert vista.status is SubscriptionStatus.TRIAL
    assert (vista.trial_ends_on, vista.paid_through, vista.suspends_on) == (None, None, None)
    assert vista.next_period == BillingPeriod(HOJE, date(2027, 2, 9))
    assert (vista.unit_count, vista.unit_price) == (2, Decimal("10.00"))
    assert vista.monthly_amount == Decimal("20.00")


def test_sem_preco_definido_so_o_valor_fica_sem_resposta() -> None:
    world = World()
    sem_preco = World(plan=replace(world.plan, unit_price=None)).seen()
    assert (sem_preco.unit_price, sem_preco.monthly_amount) == (None, None)
    assert sem_preco.status is SubscriptionStatus.TRIAL


def test_a_lista_do_admin_parte_dos_restaurantes_por_nome() -> None:
    world = World()
    world.pay()
    assert [(r.restaurant_name, r.status.value) for r in world.listed()] == [
        ("Bistrô", "trial"),
        ("Cantina", "active"),
    ]


def test_pagar_ativa_e_o_dono_ve_na_hora() -> None:
    world = World()
    paga = world.pay()
    assert paga == world.seen()
    assert (paga.status, paga.paid_through) == (SubscriptionStatus.ACTIVE, date(2027, 2, 9))
    assert paga.next_period.starts_on == date(2027, 2, 10)
    (gravado,) = world.subscriptions.payments.values()
    assert gravado.receipt.recorded_by == "admin-1"
    assert gravado.receipt.recorded_at == datetime(2027, 1, 10, 12, tzinfo=UTC)


def test_marcar_o_mesmo_pagamento_duas_vezes_nao_estende_duas_vezes() -> None:
    world = World()
    primeira = world.pay()
    outro_admin = world.guard.issue_admin("admin-2")
    assert world.pay(by=outro_admin) == primeira
    world.after(60)
    assert world.pay().paid_through == primeira.paid_through
    assert len(world.subscriptions.payments) == 1


def test_o_pagamento_seguinte_continua_o_periodo() -> None:
    world = World()
    seguinte = world.pay().next_period
    assert world.pay(seguinte.starts_on).paid_through == date(2027, 3, 9)
    assert world.seen().status is SubscriptionStatus.ACTIVE


def test_o_tempo_sozinho_leva_a_atraso_e_a_suspensa() -> None:
    world = World()
    world.pay()
    vistos = []
    for dias in (30, 1, 6, 1):
        world.after(dias)
        vista = world.seen()
        vistos.append((vista.status.value, vista.suspends_on))
    assert vistos == [
        ("active", None),
        ("overdue", date(2027, 2, 17)),
        ("overdue", date(2027, 2, 17)),
        ("suspended", None),
    ]


@pytest.mark.parametrize(
    ("erro", "pagamento"),
    [
        (PeriodAlreadyPaidError, {"amount": "21.00"}),
        (NotTheNextPeriodError, {"starts_on": date(2027, 1, 11)}),
        (InvalidMoneyError, {"amount": "0"}),
        (InvalidReceiptError, {"starts_on": date(2027, 2, 10), "received_on": date(2027, 1, 11)}),
    ],
)
def test_pagamento_recusado_nao_muda_nada(
    erro: type[Exception], pagamento: dict[str, object]
) -> None:
    world = World()
    antes = world.pay()
    with pytest.raises(erro):
        world.pay(**pagamento)  # type: ignore[arg-type]
    assert world.seen() == antes
    assert len(world.subscriptions.payments) == 1


def test_o_pagamento_de_um_restaurante_nao_toca_o_outro() -> None:
    world = World()
    world.pay(tenant=T2)
    assert world.seen().status is SubscriptionStatus.TRIAL


def test_restaurante_desconhecido() -> None:
    world = World()
    with pytest.raises(RestaurantNotFoundError, match="'nada'"):
        world.pay(tenant=TenantId("nada"))
    assert world.subscriptions.payments == {}
    orfao = world.guard.issue("dono-3", "sumiu")
    with pytest.raises(RestaurantNotFoundError):
        world.get.execute(GetSubscriptionQuery(orfao, TenantId("sumiu")))


def test_o_dia_e_o_de_brasilia_e_nao_o_do_servidor() -> None:
    world = World()
    world.pay()
    # 10/02 às 02:59 UTC ainda é dia 09 em Brasília, o último pago.
    world.clock.advance(datetime(2027, 2, 10, 2, 59, tzinfo=UTC) - world.clock.now())
    assert world.seen().status is SubscriptionStatus.ACTIVE
    world.clock.advance(datetime(2027, 2, 10, 3, tzinfo=UTC) - world.clock.now())
    assert world.seen().status is SubscriptionStatus.OVERDUE


# --- a fachada -------------------------------------------------------------------


def test_a_fachada_responde_por_todo_restaurante_sem_autorizar_nem_ler_identity() -> None:
    world = World()
    world.guard.calls.clear()
    esperado = SubscriptionState("trial", None, None, None, None, read_only=False)
    assert world.facade.subscription_state("quem-nunca-pagou") == esperado
    assert (world.guard.calls, world.restaurants.calls) == ([], [])


def test_a_fachada_diz_o_mesmo_que_a_tela() -> None:
    world = World()
    world.subscriptions.seed(
        Subscription(
            T1,
            trial_ends_on=date(2026, 12, 8),
            paid_through=date(2027, 1, 8),
            billing_day=9,
            cancelled_on=date(2027, 3, 1),
        )
    )
    vista = world.seen()
    assert vista.status is SubscriptionStatus.OVERDUE
    assert world.facade.subscription_state("t1") == SubscriptionState(
        status="overdue",
        trial_ends_on=date(2026, 12, 8),
        paid_through=date(2027, 1, 8),
        suspends_on=date(2027, 1, 16),
        cancelled_on=date(2027, 3, 1),
        read_only=False,
    )
    assert (vista.suspends_on, vista.cancelled_on) == (date(2027, 1, 16), date(2027, 3, 1))
