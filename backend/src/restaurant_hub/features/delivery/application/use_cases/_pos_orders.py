"""O pedido do PDV nos valores da entrega, ou por que ele não vira uma."""

from datetime import tzinfo

from restaurant_hub.features.delivery.application.dtos.pos_import import SkippedOrderReason
from restaurant_hub.features.delivery.application.ports.out.pos_order_reader import (
    PosOrder,
    PosOrderState,
)
from restaurant_hub.features.delivery.domain.entities.delivery import MAX_NOTE_LENGTH
from restaurant_hub.features.delivery.domain.exceptions.errors import InvalidPhoneError
from restaurant_hub.features.delivery.domain.value_objects.customer import (
    MAX_ADDRESS_LENGTH,
    MAX_CUSTOMER_NAME_LENGTH,
)
from restaurant_hub.features.delivery.domain.value_objects.phone import Phone


def skip_reason(order: PosOrder) -> SkippedOrderReason | None:
    """O que impede o pedido de virar entrega agora, ou `None`."""
    if order.state is PosOrderState.AWAITING_PAYMENT:
        return SkippedOrderReason.AWAITING_PAYMENT
    if order.address is None:
        return SkippedOrderReason.ADDRESS_MISSING
    if len(order.address) > MAX_ADDRESS_LENGTH:
        # Cortado, poderia perder o número ou o bairro sem ninguém ver.
        return SkippedOrderReason.ADDRESS_TOO_LONG
    if order.customer_name is None:
        return SkippedOrderReason.CUSTOMER_NAME_MISSING
    return None


def customer_name_of(order: PosOrder) -> str:
    """O nome no limite da entrega; cortado, ainda identifica quem recebe."""
    return _shortened(order.customer_name or "", MAX_CUSTOMER_NAME_LENGTH)


def phone_of(order: PosOrder) -> Phone | None:
    """O telefone, se é um. Ele é opcional na entrega: um valor torto não a impede."""
    if order.customer_phone is None:
        return None
    try:
        return Phone(order.customer_phone)
    except InvalidPhoneError:
        return None


def note_of(order: PosOrder, zone: tzinfo) -> str | None:
    """A observação de entrega, com a hora combinada na frente, no relógio da unidade."""
    parts = [order.note] if order.note is not None else []
    if order.scheduled_for is not None:
        local = order.scheduled_for.astimezone(zone)
        parts.insert(0, f"Agendado para {local:%d/%m às %H:%M}")
    return _shortened(". ".join(parts), MAX_NOTE_LENGTH) or None


def _shortened(text: str, limit: int) -> str:
    return text if len(text) <= limit else f"{text[: limit - 1]}…"
