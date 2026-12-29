"""A cobrança pelo provedor: o pedido do dono e o aviso de pagamento, sobre os fakes.

O aviso é entrada hostil. O que estes testes provam é que ele só diz **qual** cobrança olhar:
repetido, atrasado, fora de ordem, forjado ou de outro restaurante, a assinatura só se estende
quando o provedor confirma um pagamento nosso que ainda não contou.
"""

import dataclasses
import logging
from datetime import date
from decimal import Decimal

import pytest

from restaurant_hub.features.billing.application.errors import (
    ChargeInProgressError,
    ChargeRefusedError,
    InvalidPayerError,
    MonthlyAmountNotDefinedError,
    OnlinePaymentNotConfiguredError,
    PaymentProviderUnavailableError,
    RestaurantNotFoundError,
)
from restaurant_hub.features.billing.application.ports.out.restaurant_directory import (
    RestaurantEntry,
)
from restaurant_hub.features.billing.domain.entities.subscription import SubscriptionStatus
from restaurant_hub.features.billing.domain.value_objects.identifiers import TenantId
from restaurant_hub.features.billing.domain.value_objects.money import Money
from restaurant_hub.features.billing.domain.value_objects.payment_method import PaymentMethod
from restaurant_hub.features.billing.domain.value_objects.plan import Plan
from tests.fakes.features.billing.in_memory_restaurant_directory import (
    InMemoryRestaurantDirectory,
)
from tests.unit.features.billing.application.support import HOJE, T1, T2, World

pytestmark = pytest.mark.unit

_FIM_DO_PRIMEIRO = date(2027, 2, 9)
_FIM_DO_SEGUNDO = date(2027, 3, 9)


def _pagos(world: World, tenant: TenantId = T1) -> list[date]:
    return sorted(inicio for dono, inicio in world.subscriptions.payments if dono == tenant)


# --- o pedido ------------------------------------------------------------------------------------


@pytest.mark.parametrize("meio", list(PaymentMethod))
def test_o_dono_escolhe_o_meio_e_recebe_a_pagina(meio: PaymentMethod) -> None:
    world = World()
    cobranca = world.charge(meio)

    assert (cobranca.paid, cobranca.method, cobranca.amount) == (False, meio, Decimal("20.00"))
    assert cobranca.payment_page_url == "https://provider.invalid/pay/1"
    # O período já começou: o vencimento é amanhã, nunca hoje.
    assert cobranca.due_on == date(2027, 1, 11)
    (pedido,) = world.provider.requests.values()
    assert (pedido.method, pedido.reference) == (meio, "00000000-0000-0000-0000-000000000001")
    assert _pagos(world) == []
    (gravada,) = world.charges.charges.values()
    assert (gravada.requested_by, gravada.tenant_id) == ("dono-1", T1)


def test_com_o_mes_pago_o_vencimento_e_o_comeco_do_proximo() -> None:
    world = World()
    world.pay()
    assert world.charge().due_on == date(2027, 2, 10)


def test_pedir_de_novo_devolve_a_mesma() -> None:
    world = World()
    assert world.charge() == world.charge()
    assert len(world.provider.charges) == 1


def test_outro_meio_outro_pagador_ou_outro_valor_cancela_a_anterior() -> None:
    world = World()
    world.charge()
    world.charge(PaymentMethod.BOLETO)
    world.charge(PaymentMethod.BOLETO, tax_id="249.715.637-92")
    world.restaurants._entries = {T1: RestaurantEntry(T1, "Cantina", 3)}
    ultima = world.charge(PaymentMethod.BOLETO, tax_id="249.715.637-92")

    assert [c.status.value for c in world.provider.charges.values()] == [
        "cancelled",
        "cancelled",
        "cancelled",
        "open",
    ]
    assert ultima.amount == Decimal("30.00")


@pytest.mark.parametrize("aconteceu", ["expire", "refund"])
def test_a_vencida_ou_devolvida_da_lugar_a_outra(aconteceu: str) -> None:
    world = World()
    world.charge()
    getattr(world.provider, aconteceu)("charge-1")

    assert world.charge().payment_page_url == "https://provider.invalid/pay/2"
    # Só a vencida ainda poderia ser paga, então só ela se cancela.
    assert world.provider.calls.count("cancel_charge") == (1 if aconteceu == "expire" else 0)


def test_a_paga_sem_aviso_conta_na_volta_do_dono_e_nada_se_cobra() -> None:
    world = World()
    world.charge()
    world.provider.pay("charge-1")
    volta = world.charge(PaymentMethod.BOLETO)

    assert (volta.paid, volta.payment_page_url, volta.method) == (True, None, PaymentMethod.PIX)
    assert world.seen().paid_through == _FIM_DO_PRIMEIRO
    assert len(world.provider.charges) == 1
    world.notify()
    assert _pagos(world) == [HOJE]


def test_a_resposta_perdida_e_retomada_sem_cobrar_duas_vezes() -> None:
    world = World()
    world.provider.loses_answers = True
    with pytest.raises(PaymentProviderUnavailableError):
        world.charge()
    world.provider.loses_answers = False

    assert world.charge().payment_page_url == "https://provider.invalid/pay/1"
    assert (len(world.provider.charges), len(world.charges.charges)) == (1, 1)


def test_a_resposta_perdida_e_paga_antes_da_volta_tambem_conta() -> None:
    """O pagador recebeu o link pelo provedor; a nossa cobrança nem sabia da identidade dela."""
    world = World()
    world.provider.loses_answers = True
    with pytest.raises(PaymentProviderUnavailableError):
        world.charge()
    world.provider.pay("charge-1")
    world.notify()
    assert _pagos(world) == [HOJE]


def test_a_recusada_se_encerra_e_nao_prende_o_restaurante() -> None:
    world = World()
    world.charge()  # o pagador já existe, então a recusa é da cobrança
    world.provider.refuses = True
    with pytest.raises(ChargeRefusedError):
        world.charge(PaymentMethod.BOLETO)
    assert world.charges.find_pending(T1) is None

    world.provider.refuses = False
    assert world.charge(PaymentMethod.BOLETO).paid is False


def test_a_retomada_recusada_da_lugar_a_outra() -> None:
    world = World()
    world.charge()
    pendente = world.charges.find_pending(T1)
    assert pendente is not None
    world.charges.charges[pendente.reference] = dataclasses.replace(
        pendente, provider_reference=None
    )
    world.provider.charges.clear()
    emitir, recusadas = world.provider.issue_charge, [1]

    def recusa_a_primeira(request: object) -> object:
        if recusadas:
            recusadas.pop()
            raise ChargeRefusedError
        return emitir(request)  # type: ignore[arg-type]

    world.provider.issue_charge = recusa_a_primeira  # type: ignore[method-assign,assignment]
    assert world.charge().paid is False
    assert list(world.charges.closed) == [pendente.reference]


def test_o_cancelamento_que_falha_nao_deixa_duas_cobrancas() -> None:
    world = World()
    world.charge()

    def fora(_: str) -> None:
        raise PaymentProviderUnavailableError

    world.provider.cancel_charge = fora  # type: ignore[method-assign,assignment]
    with pytest.raises(PaymentProviderUnavailableError):
        world.charge(PaymentMethod.BOLETO)
    assert (len(world.provider.charges), world.charges.closed) == (1, {})


def test_a_removida_no_painel_do_provedor_da_lugar_a_outra() -> None:
    world = World()
    world.charge()
    world.provider.charges.clear()
    assert world.charge().paid is False
    assert len(world.charges.closed) == 1


def test_sem_pagina_nao_se_devolve_uma_cobranca_impagavel() -> None:
    world = World()
    world.charge()
    world.provider.charges["charge-1"] = dataclasses.replace(
        world.provider.charges["charge-1"], payment_page_url=None
    )
    with pytest.raises(PaymentProviderUnavailableError):
        world.charge()


def test_dois_pedidos_ao_mesmo_tempo_sao_um() -> None:
    world = World()
    with world.charges.issuing(T1), pytest.raises(ChargeInProgressError):
        world.charge()
    assert world.provider.calls == []
    assert world.charge().paid is False


def test_as_recusas_antes_do_provedor() -> None:
    desligado, sem_preco = World(online=False), World(plan=Plan(None, 14, 7))
    with pytest.raises(OnlinePaymentNotConfiguredError):
        desligado.charge()
    with pytest.raises(MonthlyAmountNotDefinedError):
        sem_preco.charge()
    sem_unidade = World(restaurants=InMemoryRestaurantDirectory(RestaurantEntry(T1, "Cantina", 0)))
    with pytest.raises(MonthlyAmountNotDefinedError):
        sem_unidade.charge()
    with pytest.raises(RestaurantNotFoundError):
        World(restaurants=InMemoryRestaurantDirectory()).charge()
    world = World()
    with pytest.raises(InvalidPayerError):
        world.charge(tax_id="123")
    for cada in (desligado, sem_preco, sem_unidade, world):
        assert (cada.provider.calls, cada.charges.charges) == ([], {})


def test_sem_provedor_o_admin_continua_marcando() -> None:
    world = World(online=False)
    assert world.pay().paid_through == _FIM_DO_PRIMEIRO


# --- o aviso -------------------------------------------------------------------------------------


def test_o_aviso_da_cobranca_paga_estende_um_periodo() -> None:
    world = World()
    world.charge()
    world.provider.pay("charge-1", paid_on=HOJE)
    world.notify()

    vista = world.seen()
    assert (vista.status, vista.paid_through) == (SubscriptionStatus.ACTIVE, _FIM_DO_PRIMEIRO)
    (pagamento,) = world.subscriptions.payments.values()
    assert pagamento.receipt.recorded_by == "payment_provider"
    assert pagamento.receipt.amount == Money(Decimal("20.00"))
    assert pagamento.receipt.received_on == HOJE


def test_o_aviso_repetido_nao_estende_de_novo() -> None:
    world = World()
    world.charge()
    world.provider.pay("charge-1")
    for _ in range(3):
        world.notify()
        world.after(1)
    assert _pagos(world) == [HOJE]


def test_o_aviso_que_chega_antes_do_pagamento_nao_faz_nada() -> None:
    world = World()
    world.charge()
    world.notify()
    world.provider.expire("charge-1")
    world.notify()
    assert _pagos(world) == []
    world.provider.pay("charge-1")
    world.notify()
    assert _pagos(world) == [HOJE]


@pytest.mark.parametrize("forjada", ["charge-9", "t1", "", "../payments", "x" * 1_000])
def test_a_cobranca_que_o_provedor_nao_conhece_nao_faz_nada(forjada: str) -> None:
    world = World()
    world.charge()
    world.notify(forjada)
    assert _pagos(world) == []


def test_o_aviso_forjado_de_cobranca_nossa_em_aberto_nao_faz_nada() -> None:
    """Quem descobrisse o token e a identidade da cobrança ainda teria de pagá-la."""
    world = World()
    world.charge()
    world.notify("charge-1")
    assert _pagos(world) == []


def test_a_cobranca_paga_que_nao_pedimos_nao_faz_nada(caplog: pytest.LogCaptureFixture) -> None:
    """A referência é texto livre no provedor: até o id de um restaurante nosso não paga nada."""
    world = World()
    world.charge()
    world.provider.charges["charge-1"] = dataclasses.replace(
        world.provider.charges["charge-1"], reference="t1"
    )
    world.provider.pay("charge-1")
    with caplog.at_level(logging.WARNING):
        world.notify()
    assert _pagos(world) == []
    assert "não foi pedida por esta plataforma" in caplog.text


def test_o_pagamento_de_um_restaurante_nao_toca_o_outro() -> None:
    world = World()
    world.charge()
    world.charge(tenant=T2)
    world.provider.pay("charge-2")
    world.notify("charge-1")
    world.notify("charge-2")
    assert (_pagos(world, T1), _pagos(world, T2)) == ([], [HOJE])


def test_o_que_o_admin_marcou_por_fora_empurra_o_dinheiro_para_o_mes_seguinte() -> None:
    world = World()
    world.charge()
    world.pay()
    world.provider.pay("charge-1")
    world.notify()
    assert _pagos(world) == [HOJE, date(2027, 2, 10)]
    assert world.seen().paid_through == _FIM_DO_SEGUNDO


def test_depois_da_suspensao_o_pagamento_recomeca_de_hoje() -> None:
    world = World()
    world.pay()
    world.charge()
    world.after(60)
    assert world.seen().status is SubscriptionStatus.SUSPENDED
    world.provider.pay("charge-1", paid_on=date(2027, 3, 11))
    world.notify()
    assert _pagos(world) == [HOJE, date(2027, 3, 11)]
    assert world.seen().status is SubscriptionStatus.ACTIVE


def test_a_encerrada_que_foi_paga_ainda_conta() -> None:
    """O boleto cancelado pode ter sido pago no banco antes: o dinheiro é do restaurante."""
    world = World()
    world.charge(PaymentMethod.BOLETO)
    world.charge(PaymentMethod.PIX)
    world.provider.pay("charge-1")
    world.notify()
    assert _pagos(world) == [HOJE]


def test_o_estorno_nao_desfaz_o_periodo_mas_deixa_rastro(
    caplog: pytest.LogCaptureFixture,
) -> None:
    world = World()
    world.charge()
    world.provider.pay("charge-1")
    world.notify()
    antes = world.seen()
    world.provider.refund("charge-1")
    with caplog.at_level(logging.WARNING):
        world.notify()
    assert world.seen() == antes
    assert "devolvida ou contestada" in caplog.text


def test_o_dia_do_provedor_adiante_do_nosso_vira_hoje() -> None:
    world = World()
    world.charge()
    world.provider.pay("charge-1", paid_on=date(2027, 1, 11))
    world.notify()
    (pagamento,) = world.subscriptions.payments.values()
    assert pagamento.receipt.received_on == HOJE


def test_a_mesma_referencia_paga_por_outra_cobranca_grita_no_log(
    caplog: pytest.LogCaptureFixture,
) -> None:
    world = World()
    world.charge()
    world.provider.pay("charge-1")
    world.notify()
    world.provider.charges["charge-7"] = dataclasses.replace(
        world.provider.charges["charge-1"], provider_reference="charge-7"
    )
    with caplog.at_level(logging.ERROR):
        world.notify("charge-7")
    assert _pagos(world) == [HOJE]
    assert "há dinheiro sem período" in caplog.text


def test_sem_conferir_o_aviso_falha_para_ser_reenviado() -> None:
    world = World()
    world.charge()
    world.provider.pay("charge-1")
    world.provider.unavailable = True
    with pytest.raises(PaymentProviderUnavailableError):
        world.notify()
    assert _pagos(world) == []
    world.provider.unavailable = False
    world.notify()
    assert _pagos(world) == [HOJE]


def test_nada_de_quem_paga_vai_para_o_log(caplog: pytest.LogCaptureFixture) -> None:
    world = World()
    with caplog.at_level(logging.DEBUG):
        world.charge()
        world.provider.pay("charge-1")
        world.notify()
    assert not any(dado in caplog.text for dado in ("Cantina Ltda", "191", "financeiro@"))
