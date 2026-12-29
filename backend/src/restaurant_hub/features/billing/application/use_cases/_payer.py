"""Quem paga, conferido na forma. Se o documento existe, quem diz é o provedor."""

import re
from typing import Final

from restaurant_hub.features.billing.application.errors import InvalidPayerError
from restaurant_hub.features.billing.application.ports.out.payment_provider import Payer

_PUNCTUATION: Final = re.compile(r"[.\-/ ]")
# CPF, ou CNPJ com as doze primeiras posições de letra ou algarismo (IN RFB 2.229/2024).
_TAX_ID: Final = re.compile(r"[0-9]{11}|[0-9A-Z]{12}[0-9]{2}")
_EMAIL: Final = re.compile(r"[^\s@]+@[^\s@]+\.[^\s@]+")
_MAX_NAME: Final = 200
_MAX_EMAIL: Final = 254


def to_payer(name: str, tax_id: str, email: str) -> Payer:
    """O pagador, com o documento sem pontuação.

    Raises:
        InvalidPayerError: nome vazio ou longo demais, documento ou e-mail fora da forma.
    """
    clean_name, clean_email = name.strip(), email.strip()
    clean_tax_id = _PUNCTUATION.sub("", tax_id).upper()
    if not 1 <= len(clean_name) <= _MAX_NAME or not clean_name.isprintable():
        raise InvalidPayerError("informe o nome ou a razão social")
    if _TAX_ID.fullmatch(clean_tax_id) is None:
        raise InvalidPayerError("informe um CPF ou CNPJ")
    if len(clean_email) > _MAX_EMAIL or _EMAIL.fullmatch(clean_email) is None:
        raise InvalidPayerError("informe um e-mail")
    return Payer(name=clean_name, tax_id=clean_tax_id, email=clean_email)
