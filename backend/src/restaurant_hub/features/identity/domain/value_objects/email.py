"""Value object Email — endereço de login do usuário.

Frozen e auto-validado: normaliza (trim + lowercase) e valida um formato
pragmático no `__post_init__`. **Não** implementa a RFC 5322 (concept §7):
validação exaustiva de e-mail é fonte de falso-negativo. O que o domínio garante é
que um `Email` nunca existe malformado: sem byte NUL nem surrogate solto, que a
regex aceitaria e o banco recusa (Stage 3.5, D8; issue #425), e curto o bastante
para ser um endereço e caber no índice da coluna. A **unicidade global** do e-mail
é invariante de persistência (Stage 2.3), não deste value object.
"""

import re
from dataclasses import dataclass
from typing import Final

from restaurant_hub.features.identity.domain.exceptions.errors import InvalidEmailError
from restaurant_hub.features.identity.domain.value_objects._text import is_storable_text

# local@dominio.tld — sem espaços, exatamente um "@", com ponto no domínio.
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

# O limite do endereço no envelope do e-mail (RFC 5321 §4.5.3.1.3, sem os dois sinais).
MAX_EMAIL_LENGTH: Final = 254


@dataclass(frozen=True)
class Email:
    """Endereço de e-mail normalizado e validado.

    Attributes:
        value: e-mail já normalizado (trim + lowercase).
    """

    value: str

    def __post_init__(self) -> None:
        # O byte NUL **passa** na regex (`\s` não o casa) e segue até o `psycopg`,
        # que o recusa client-side em `exists_by_email` — 500 em `POST /users`,
        # `POST /users/invitations`, `POST /auth/login` e, sem esta linha, na rota
        # de login do funcionário da Stage 3.5 (medido no Checkpoint A daquela
        # Stage; concept 3.5 D8). O surrogate solto faz o mesmo (issue #425).
        if not is_storable_text(self.value):
            raise InvalidEmailError(self.value)
        normalized = self.value.strip().lower()
        # O comprimento antes da regex, que não precisa ler um texto enorme.
        if len(normalized) > MAX_EMAIL_LENGTH or not _EMAIL_RE.match(normalized):
            # Reporta o valor original recebido, não o normalizado.
            raise InvalidEmailError(self.value)
        # frozen=True bloqueia o setattr comum; normalizar exige contorná-lo.
        object.__setattr__(self, "value", normalized)
