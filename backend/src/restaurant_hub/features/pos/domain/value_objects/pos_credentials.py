"""As chaves com que se lê o PDV do restaurante.

Vão num cabeçalho HTTP: só entram caracteres ASCII visíveis, sem espaço nem quebra de linha, que
abriria outro cabeçalho. Nem o `repr` nem a recusa mostram o valor.
"""

from dataclasses import dataclass, field
from typing import Final

from restaurant_hub.features.pos.domain.exceptions.errors import InvalidPosCredentialsError

MAX_KEY_LENGTH: Final = 500

_FIRST_VISIBLE: Final = "!"
_LAST_VISIBLE: Final = "~"


def _check_key(value: str, name: str) -> None:
    if not value:
        raise InvalidPosCredentialsError(f"a {name} está vazia")
    if len(value) > MAX_KEY_LENGTH:
        raise InvalidPosCredentialsError(f"a {name} passa de {MAX_KEY_LENGTH} caracteres")
    if not all(_FIRST_VISIBLE <= char <= _LAST_VISIBLE for char in value):
        raise InvalidPosCredentialsError(f"a {name} tem um caractere que uma chave não tem")


@dataclass(frozen=True)
class PosCredentials:
    """O par de chaves que o suporte do PDV entrega ao restaurante."""

    access_key: str = field(repr=False)
    secret_key: str = field(repr=False)

    def __post_init__(self) -> None:
        _check_key(self.access_key, "chave de acesso")
        _check_key(self.secret_key, "chave secreta")
