"""Adapter de saída: o valor do link do entregador, sobre `secrets` e SHA-256.

A forma do `Sha256SignupLinkIssuer` de billing. Sem sal nem KDF, porque a entrada tem 256 bits
aleatórios: não há dicionário a percorrer.
"""

import hashlib
import secrets
from typing import Final

from restaurant_hub.features.delivery.application.ports.out.courier_link_issuer import (
    IssuedCourierToken,
)

_ENTROPY_BYTES: Final = 32


class Sha256CourierLinkIssuer:
    """Implementação de `CourierLinkIssuer`."""

    def issue(self) -> IssuedCourierToken:
        """L-CI1 — 256 bits, em texto que entra em URL sem escape."""
        token = secrets.token_urlsafe(_ENTROPY_BYTES)
        return IssuedCourierToken(token=token, fingerprint=self.fingerprint(token))

    def fingerprint(self, token: str) -> str:
        """L-CI2 — o valor vem de quem pede: um surrogate solto é só mais um link desconhecido."""
        return hashlib.sha256(token.encode("utf-8", "surrogatepass")).hexdigest()
