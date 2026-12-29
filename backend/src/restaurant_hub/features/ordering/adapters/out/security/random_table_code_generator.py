"""Adapter de `TableCodeGenerator` sobre `secrets` (L-TC1)."""

import secrets
from typing import Final

from restaurant_hub.features.ordering.domain.value_objects.table_code import TableCode

# 128 bits, que em base64url dão os 22 caracteres do piso do domínio (ADR 11.1.0001 §2).
_ENTROPY_BYTES: Final = 16


class RandomTableCodeGenerator:
    """Sorteia o código da mesa."""

    def next_code(self) -> TableCode:
        """Um código novo, em base64url."""
        return TableCode(secrets.token_urlsafe(_ENTROPY_BYTES))
