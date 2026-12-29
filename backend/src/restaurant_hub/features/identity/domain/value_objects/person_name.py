"""O nome da pessoa na conta (issue #437, ADR 0.0.0039).

É dado pessoal e **opcional**: a conta sem nome é estado legítimo, e nenhuma decisão de acesso o
consulta. Serve para dizer quem lançou algo sem mostrar o e-mail.
"""

from dataclasses import dataclass, field
from typing import Final

from restaurant_hub.features.identity.domain.exceptions.errors import InvalidNameError
from restaurant_hub.features.identity.domain.value_objects._text import is_storable_text

# O mesmo teto do cadastro público, em billing.
MAX_PERSON_NAME_LENGTH: Final = 120


@dataclass(frozen=True)
class PersonName:
    """O nome como foi escrito, sem normalizar, como os outros nomes do BC (ADR 2.3.0005).

    Attributes:
        value: o nome, fora do `repr`, para não chegar a log nem a traceback.
    """

    value: str = field(repr=False)

    def __post_init__(self) -> None:
        if not self.value.strip() or not is_storable_text(self.value):
            raise InvalidNameError("pessoa")
        if len(self.value) > MAX_PERSON_NAME_LENGTH:
            raise InvalidNameError(
                "pessoa", reason=f"pode ter no máximo {MAX_PERSON_NAME_LENGTH} caracteres"
            )

    @classmethod
    def if_valid(cls, raw: str) -> "PersonName | None":
        """O nome, ou `None` quando a conta não o aceita.

        É para o nome **copiado** de outro cadastro: o do funcionário não tem teto, e a falta de
        um nome não pode impedir o login dele. Quem digita o próprio nome recebe a recusa.
        """
        try:
            return cls(raw)
        except InvalidNameError:
            return None
