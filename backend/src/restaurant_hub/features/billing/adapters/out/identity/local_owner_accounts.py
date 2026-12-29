"""Adapter de saída: o `OwnerAccounts` de billing sobre a fachada de cadastro de identity.

Traduz as recusas de identity para o vocabulário de billing (L-OA3). Sem isso, o segundo de dois
cliques no mesmo link receberia o 409 de identity, com o id do restaurante no texto.
"""

from restaurant_hub.features.billing.application.errors import InvalidSignupLinkError
from restaurant_hub.features.billing.application.ports.out.owner_accounts import OwnerEmail
from restaurant_hub.features.billing.domain.entities.signup import is_storable_text
from restaurant_hub.features.billing.domain.exceptions.errors import InvalidSignupError
from restaurant_hub.features.billing.domain.value_objects.identifiers import TenantId
from restaurant_hub.features.identity.application.facade import (
    EmailAlreadyRegisteredError,
    IdentitySignupFacade,
    InvalidEmailError,
    RestaurantAlreadyExistsError,
)


class LocalOwnerAccounts:
    """Implementação in-process do `OwnerAccounts`."""

    def __init__(self, signup: IdentitySignupFacade) -> None:
        self._signup = signup

    def check_email(self, raw: str) -> OwnerEmail:
        """L-OA1. O surrogate solto passa no formato de identity e pararia o banco."""
        if not is_storable_text(raw):
            raise InvalidSignupError("e-mail inválido")
        try:
            found = self._signup.email(raw)
        except InvalidEmailError as exc:
            raise InvalidSignupError("e-mail inválido") from exc
        return OwnerEmail(address=found.address, has_account=found.registered)

    def open_restaurant(self, tenant_id: TenantId, *, name: str, owner_email: str) -> str:
        """L-OA2 e L-OA3."""
        try:
            return self._signup.open_restaurant(
                restaurant_id=tenant_id, name=name, owner_email=owner_email
            )
        except (RestaurantAlreadyExistsError, EmailAlreadyRegisteredError) as exc:
            raise InvalidSignupLinkError() from exc
