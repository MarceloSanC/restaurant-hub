"""O teto do nome novo de funcionário e de função (ADR 0.0.0041)."""

from typing import Final

from restaurant_hub.features.staff.domain.exceptions.errors import InvalidNameError

MAX_NAME_LENGTH: Final = 120


def assert_new_name(entity: str, name: str) -> None:
    """Recusa o nome acima do teto, em quem cria e em quem renomeia.

    Não é do construtor: a reidratação e a cópia para outra unidade passam por ele, e um nome
    gravado antes do teto continua legível.

    Raises:
        InvalidNameError: o nome passa de `MAX_NAME_LENGTH`.
    """
    if len(name) > MAX_NAME_LENGTH:
        raise InvalidNameError(entity, f"pode ter no máximo {MAX_NAME_LENGTH} caracteres")
