"""Port de saída: o valor secreto do link de confirmação e a impressão digital dele.

Lei: `issue().fingerprint == fingerprint(issue().value)`. Só a impressão digital é gravada.
"""

from dataclasses import dataclass, field
from typing import Protocol


@dataclass(frozen=True)
class IssuedSignupLink:
    """O valor, que só existe dentro do e-mail, e a impressão digital que se grava."""

    value: str = field(repr=False)
    fingerprint: str = field(repr=False)


class SignupLinkIssuer(Protocol):
    """Emite o valor do link."""

    def issue(self) -> IssuedSignupLink:
        """Um valor novo, impossível de adivinhar."""
        ...

    def fingerprint(self, value: str) -> str:
        """A impressão digital de `value`, sempre a mesma."""
        ...
