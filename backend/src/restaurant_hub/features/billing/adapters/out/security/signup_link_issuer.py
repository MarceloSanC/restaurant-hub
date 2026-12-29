"""Adapter de saída: o valor do link de confirmação, sobre `secrets` e SHA-256.

A forma do `Sha256SetupTokenIssuer` de identity, e um adapter à parte pela mesma razão que separa
aquele do emissor de sessão (ADR 2.5.0002): trocar a derivação de um não pode invalidar os links do
outro. SHA-256 sem sal nem KDF basta porque a entrada tem 256 bits aleatórios: não há dicionário a
percorrer, e um KDF numa rota pública sem limite seria um vetor de negação de serviço.
"""

import hashlib
import secrets
from typing import Final

from restaurant_hub.features.billing.application.ports.out.signup_link_issuer import (
    IssuedSignupLink,
)

_ENTROPY_BYTES: Final = 32


class Sha256SignupLinkIssuer:
    """Implementação de `SignupLinkIssuer`."""

    def issue(self) -> IssuedSignupLink:
        """Um valor de 256 bits, que entra em URL sem escape."""
        value = secrets.token_urlsafe(_ENTROPY_BYTES)
        return IssuedSignupLink(value=value, fingerprint=self.fingerprint(value))

    def fingerprint(self, value: str) -> str:
        """O SHA-256 do valor, em hexadecimal.

        O valor vem de quem pede: um surrogate solto é só mais um link desconhecido, não um erro.
        """
        return hashlib.sha256(value.encode("utf-8", "surrogatepass")).hexdigest()
