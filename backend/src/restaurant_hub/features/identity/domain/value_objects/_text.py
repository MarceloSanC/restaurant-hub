"""O texto que chega de fora e que o banco não guarda, e o teto dos nomes do BC."""

from typing import Final

from restaurant_hub.features.identity.domain.exceptions.errors import InvalidNameError

MAX_NAME_LENGTH: Final = 120
"""O teto do nome de restaurante, unidade e pessoa (issue #451)."""


def assert_name_length(entity: str, name: str) -> None:
    """Recusa o nome novo acima do teto.

    Vale na entrada (criar, renomear), não no construtor: um nome gravado antes do teto continua
    legível (ADR 0.0.0032, nota de 2026-12-29).

    Raises:
        InvalidNameError: o nome passa de `MAX_NAME_LENGTH`.
    """
    if len(name) > MAX_NAME_LENGTH:
        raise InvalidNameError(entity, reason=f"pode ter no máximo {MAX_NAME_LENGTH} caracteres")


def is_storable_text(value: str) -> bool:
    """Se o Postgres aceita o texto.

    O byte NUL ele não guarda em `text` (ADR 3.4.0003), e o surrogate solto (`"\\ud800"` num JSON)
    não se codifica em UTF-8: sem esta conferência, os dois viram erro do driver.
    """
    return not any(char == "\x00" or "\ud800" <= char <= "\udfff" for char in value)
