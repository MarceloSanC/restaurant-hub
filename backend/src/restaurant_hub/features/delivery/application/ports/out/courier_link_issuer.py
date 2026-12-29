"""Port de saída: o valor secreto do link do entregador e a impressão digital dele.

- **L-CI1** — `issue()` devolve um valor novo, de fonte criptográfica, que nada na saída ajuda a
  adivinhar.
- **L-CI2** — `issue().fingerprint == fingerprint(issue().token)`. Só a impressão digital é gravada.
"""

from dataclasses import dataclass, field
from typing import Protocol


@dataclass(frozen=True)
class IssuedCourierToken:
    """O valor, que só quem gerou o link recebe, e a impressão digital que se grava."""

    token: str = field(repr=False)
    fingerprint: str = field(repr=False)


class CourierLinkIssuer(Protocol):
    """Emite o valor do link."""

    def issue(self) -> IssuedCourierToken:
        """Um valor novo (L-CI1)."""
        ...

    def fingerprint(self, token: str) -> str:
        """A impressão digital de qualquer texto recebido, sempre a mesma (L-CI2)."""
        ...
