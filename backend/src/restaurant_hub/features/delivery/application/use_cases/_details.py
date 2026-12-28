"""O que foi digitado numa entrega, nos valores do domínio — ao criar e ao corrigir."""

from restaurant_hub.features.delivery.application.dtos.commands import DeliveryDetails
from restaurant_hub.features.delivery.domain.value_objects.amount_due import AmountDue
from restaurant_hub.features.delivery.domain.value_objects.customer import Customer
from restaurant_hub.features.delivery.domain.value_objects.phone import Phone


def customer_of(details: DeliveryDetails) -> Customer:
    """O cliente digitado.

    Raises:
        InvalidCustomerError, InvalidPhoneError: do domínio.
    """
    phone = details.customer_phone
    return Customer(
        name=details.customer_name,
        address=details.address,
        phone=Phone(phone) if phone is not None else None,
    )


def amount_due_of(details: DeliveryDetails) -> AmountDue:
    """O valor digitado.

    Raises:
        InvalidAmountDueError: do domínio.
    """
    return AmountDue(details.amount_due)
