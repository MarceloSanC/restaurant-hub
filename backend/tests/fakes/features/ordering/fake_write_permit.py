"""Fake de `WritePermit`: os restaurantes que só consultam."""

from restaurant_hub.features.ordering.application.ports.out.write_permit import WritePermit
from restaurant_hub.features.ordering.domain.value_objects.identifiers import TenantId


class FakeWritePermit:
    """Todos gravam, menos quem está em `read_only`."""

    def __init__(self) -> None:
        self.read_only: set[TenantId] = set()

    def accepts_writes(self, tenant_id: TenantId) -> bool:
        return tenant_id not in self.read_only


_conforms: WritePermit = FakeWritePermit()
