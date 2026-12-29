"""Os meios de pagamento da assinatura."""

from enum import StrEnum


class PaymentMethod(StrEnum):
    """O que o dono escolhe; o resto acontece na página do provedor."""

    CREDIT_CARD = "credit_card"
    PIX = "pix"
    BOLETO = "boleto"
