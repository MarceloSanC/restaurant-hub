"""O cadastro público, da resposta ao formulário até a confirmação pelo e-mail.

**Cadastro não é restaurante.** Até a confirmação ele é só este registro: nenhuma conta e nenhum
restaurante existem (ADR 13.5.0001). Depois dela, fica como o registro de quem aceitou os termos,
qual versão e quando. O texto dos termos não mora aqui.
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Final

from restaurant_hub.features.billing.domain.exceptions.errors import InvalidSignupError
from restaurant_hub.features.billing.domain.value_objects.identifiers import TenantId

# A rota é pública: sem teto, qualquer um gravaria textos enormes.
MAX_NAME_LENGTH: Final = 120
# O limite do endereço no envelope do e-mail (RFC 5321 §4.5.3.1.3, sem os dois sinais).
MAX_EMAIL_LENGTH: Final = 254


@dataclass(frozen=True)
class Signup:
    """Um pedido de cadastro.

    Attributes:
        tenant_id: o id que o restaurante **terá** se o cadastro for confirmado.
        restaurant_name: o nome do restaurante.
        owner_name: o nome de quem se cadastrou e aceitou os termos.
        owner_email: o e-mail dele, já normalizado por identity.
        terms_version: a versão dos termos aceita.
        accepted_at: quando aceitou.
        link_fingerprint: a impressão digital do valor que vai no link de confirmação.
        expires_at: o primeiro instante em que o link já não vale.
        confirmed_at: quando o link foi usado; `None` até lá.
    """

    tenant_id: TenantId
    restaurant_name: str
    owner_name: str
    owner_email: str
    terms_version: str
    accepted_at: datetime
    link_fingerprint: str = field(repr=False)
    expires_at: datetime
    confirmed_at: datetime | None = None

    def __post_init__(self) -> None:
        # Conferido no pedido, e não só na confirmação: um nome que identity recusasse depois
        # deixaria um link que falha para sempre.
        _check_name("nome do restaurante", self.restaurant_name)
        _check_name("nome do dono", self.owner_name)
        if len(self.owner_email) > MAX_EMAIL_LENGTH:
            raise InvalidSignupError("o e-mail é longo demais")
        if not self.terms_version.strip():
            raise InvalidSignupError("falta a versão dos termos")

    def is_open(self, now: datetime) -> bool:
        """Se o link ainda está no prazo. O que o gasta é a conta criada, não este registro."""
        return now < self.expires_at


def is_storable_text(value: str) -> bool:
    """Se o banco aceita o texto: sem byte NUL e sem surrogate solto (`"\\ud800"` num JSON)."""
    return not any(char == "\x00" or "\ud800" <= char <= "\udfff" for char in value)


def _check_name(what: str, name: str) -> None:
    if not name.strip():
        raise InvalidSignupError(f"falta o {what}")
    if len(name) > MAX_NAME_LENGTH:
        raise InvalidSignupError(f"o {what} passa de {MAX_NAME_LENGTH} caracteres")
    if not is_storable_text(name):
        raise InvalidSignupError(f"o {what} tem um caractere inválido")
