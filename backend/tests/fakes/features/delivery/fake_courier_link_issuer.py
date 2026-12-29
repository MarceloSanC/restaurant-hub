"""Fake de `CourierLinkIssuer`: valores em sequência, sob L-CI2."""

from restaurant_hub.features.delivery.application.ports.out.courier_link_issuer import (
    CourierLinkIssuer,
    IssuedCourierToken,
)


class FakeCourierLinkIssuer:
    """O primeiro valor é `token-1`."""

    def __init__(self) -> None:
        self._issued = 0

    def issue(self) -> IssuedCourierToken:
        self._issued += 1
        token = f"token-{self._issued}"
        return IssuedCourierToken(token, self.fingerprint(token))

    def fingerprint(self, token: str) -> str:
        return f"digest-of-{token}"


_conforms: CourierLinkIssuer = FakeCourierLinkIssuer()
