"""Fake do `SignupLinkIssuer`: valores previsíveis, na ordem em que foram emitidos."""

from restaurant_hub.features.billing.application.ports.out.signup_link_issuer import (
    IssuedSignupLink,
    SignupLinkIssuer,
)


class FakeSignupLinkIssuer:
    """`link-1`, `link-2`, …, e a impressão digital `fp::<valor>`."""

    def __init__(self) -> None:
        self._issued = 0

    def issue(self) -> IssuedSignupLink:
        self._issued += 1
        value = f"link-{self._issued}"
        return IssuedSignupLink(value, self.fingerprint(value))

    def fingerprint(self, value: str) -> str:
        return f"fp::{value}"


_conforms: SignupLinkIssuer = FakeSignupLinkIssuer()
