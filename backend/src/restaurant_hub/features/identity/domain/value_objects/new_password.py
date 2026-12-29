"""A senha que alguém está escolhendo agora (ADR 0.0.0038).

É o tipo dos commands que criam ou trocam senha: por construção, nenhum caminho grava uma senha
fora da regra. **O login não passa por aqui**: quem já tem conta entra com a senha que tem.
"""

from dataclasses import dataclass, field
from typing import Final

from restaurant_hub.features.identity.domain.exceptions.errors import InvalidPasswordError
from restaurant_hub.features.identity.domain.value_objects._text import is_storable_text

# Os mesmos números da tela (ADR 0.0.0002 do frontend): mudam juntos.
MIN_PASSWORD_LENGTH: Final = 12
MAX_PASSWORD_LENGTH: Final = 128


@dataclass(frozen=True)
class NewPassword:
    """Só o comprimento conta, em caracteres; não há regra de composição.

    A senha é guardada como veio: sem tirar espaço, sem trocar caixa e sem cortar.

    Attributes:
        value: a senha em claro, fora do `repr`.
    """

    value: str = field(repr=False)

    def __post_init__(self) -> None:
        if len(self.value) < MIN_PASSWORD_LENGTH:
            raise InvalidPasswordError(
                f"a senha precisa ter pelo menos {MIN_PASSWORD_LENGTH} caracteres"
            )
        if len(self.value) > MAX_PASSWORD_LENGTH:
            raise InvalidPasswordError(
                f"a senha pode ter no máximo {MAX_PASSWORD_LENGTH} caracteres"
            )
        if not is_storable_text(self.value):
            raise InvalidPasswordError("a senha tem um caractere inválido")
