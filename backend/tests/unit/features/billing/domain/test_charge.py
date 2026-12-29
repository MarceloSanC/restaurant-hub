"""A cobrança pedida ao provedor: o que ela recusa e quando serve a um pedido novo."""

from dataclasses import replace
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest

from restaurant_hub.features.billing.domain.entities.charge import SubscriptionCharge
from restaurant_hub.features.billing.domain.exceptions.errors import (
    InvalidIdentifierError,
    InvalidReceiptError,
)
from restaurant_hub.features.billing.domain.value_objects.identifiers import TenantId
from restaurant_hub.features.billing.domain.value_objects.money import Money
from restaurant_hub.features.billing.domain.value_objects.payment_method import PaymentMethod

pytestmark = pytest.mark.unit

_VALOR = Money(Decimal("20.00"))
_COBRANCA = SubscriptionCharge(
    reference="ref-1",
    tenant_id=TenantId("t1"),
    requested_by="dono-1",
    payer_reference="payer-1",
    method=PaymentMethod.PIX,
    amount=_VALOR,
    due_on=date(2027, 1, 11),
    created_at=datetime(2027, 1, 10, tzinfo=UTC),
)


def test_sem_referencia_autor_ou_fuso_nao_existe() -> None:
    with pytest.raises(InvalidIdentifierError):
        replace(_COBRANCA, reference=" ")
    with pytest.raises(InvalidIdentifierError):
        replace(_COBRANCA, requested_by=" ")
    with pytest.raises(InvalidReceiptError):
        replace(_COBRANCA, created_at=datetime(2027, 1, 10))


def test_serve_ao_pedido_do_mesmo_pagador_meio_e_valor() -> None:
    assert _COBRANCA.asks_the_same("payer-1", PaymentMethod.PIX, Money(Decimal(20)))
    assert not _COBRANCA.asks_the_same("payer-2", PaymentMethod.PIX, _VALOR)
    assert not _COBRANCA.asks_the_same("payer-1", PaymentMethod.BOLETO, _VALOR)
    assert not _COBRANCA.asks_the_same("payer-1", PaymentMethod.PIX, Money(Decimal(21)))
