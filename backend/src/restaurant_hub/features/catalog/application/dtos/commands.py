"""Commands — a entrada dos use cases de escrita do BC catalog.

`actor` é a credencial verificada, opaca, e fica fora do `repr` (ADR 3.7.0001 §2).
"""

from dataclasses import dataclass, field

from restaurant_hub.features.catalog.application.ports.out.access_guard import Actor
from restaurant_hub.features.catalog.domain.value_objects.identifiers import ProductId, TenantId


@dataclass(frozen=True)
class CreateProductCommand:
    """Cadastra um produto, que nasce ativo."""

    actor: Actor = field(repr=False)
    tenant_id: TenantId
    name: str
    group: str | None = None
    pos_code: str | None = None


@dataclass(frozen=True)
class UpdateProductCommand:
    """Substitui o cadastro inteiro do produto sobre a versão que o editor viu.

    Nenhum campo tem default: o que não veio seria lido como "apague", e isso é escolha de
    quem chama.
    """

    actor: Actor = field(repr=False)
    tenant_id: TenantId
    product_id: ProductId
    name: str
    group: str | None
    pos_code: str | None
    active: bool
    expected_version: int
