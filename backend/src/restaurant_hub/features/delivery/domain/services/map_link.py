"""O link do Google Maps de uma parada (ADR 12.3.0001).

Só monta o texto: o servidor não chama o Google. O endereço chega lá quando alguém abre o link.
"""

from typing import Final
from urllib.parse import quote

_DIRECTIONS: Final = "https://www.google.com/maps/dir/?api=1&destination="


def map_link(address: str) -> str:
    """A rota de onde a pessoa está até o endereço, e nada além do endereço."""
    return _DIRECTIONS + quote(address, safe="")
