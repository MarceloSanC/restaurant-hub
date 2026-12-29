"""Port de saída: a contagem das requisições sem login (ADR 11.4.0001 §6).

- **L-RL1** — cada chave tem a própria contagem, por minuto; as primeiras `limit` cabem e as
  seguintes não, também quando chegam juntas.
- **L-RL2** — a recusa diz em quantos segundos, ao menos um, a contagem recomeça.
"""

from typing import Protocol


class RequestLimiter(Protocol):
    """Conta requisições por chave."""

    def hit(self, key: str, *, limit: int) -> int | None:
        """Conta uma requisição: `None` se ela cabe, ou em quantos segundos tentar de novo."""
        ...
