"""Commands do BC pos. Todos levam o ator: o use case autoriza de novo."""

from dataclasses import dataclass, field

from restaurant_hub.features.pos.application.ports.out.access_guard import Actor
from restaurant_hub.features.pos.domain.value_objects.identifiers import TenantId, UnitId


@dataclass(frozen=True)
class ImportSalesFileCommand:
    """Gravar a venda dos dias de um arquivo no modelo do Restaurant Hub.

    Attributes:
        content: os bytes do arquivo, como o navegador os enviou; fora do `repr`.
    """

    actor: Actor
    tenant_id: TenantId
    unit_id: UnitId
    content: bytes = field(repr=False)
