"""Fake in-memory do `OwnerAccounts` (L-OA1 a L-OA3)."""

from restaurant_hub.features.billing.application.errors import InvalidSignupLinkError
from restaurant_hub.features.billing.application.ports.out.owner_accounts import (
    OwnerAccounts,
    OwnerEmail,
)
from restaurant_hub.features.billing.domain.exceptions.errors import InvalidSignupError
from restaurant_hub.features.billing.domain.value_objects.identifiers import TenantId


class InMemoryOwnerAccounts:
    """As contas por e-mail e os restaurantes abertos; `calls` registra cada operação."""

    def __init__(self, *registered: str) -> None:
        self.registered = set(registered)
        self.restaurants: dict[TenantId, tuple[str, str]] = {}
        self.owner_names: dict[TenantId, str] = {}
        self.calls: list[str] = []
        self.fail_open_with: Exception | None = None

    def check_email(self, raw: str) -> OwnerEmail:
        self.calls.append("check_email")
        address = raw.strip().lower()
        if "@" not in address:
            raise InvalidSignupError("e-mail inválido")
        return OwnerEmail(address, address in self.registered)

    def open_restaurant(
        self, tenant_id: TenantId, *, name: str, owner_email: str, owner_name: str
    ) -> str:
        self.calls.append("open_restaurant")
        if self.fail_open_with is not None:
            raise self.fail_open_with
        if tenant_id in self.restaurants or owner_email in self.registered:
            raise InvalidSignupLinkError()
        self.restaurants[tenant_id] = (name, owner_email)
        self.owner_names[tenant_id] = owner_name
        self.registered.add(owner_email)
        return f"https://app.test/definir-senha?token=senha-{tenant_id}"


_conforms: OwnerAccounts = InMemoryOwnerAccounts()
