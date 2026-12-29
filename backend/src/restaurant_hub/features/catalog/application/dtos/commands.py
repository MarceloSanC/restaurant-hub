"""Commands — a entrada dos use cases de escrita do BC catalog.

`actor` é a credencial verificada, opaca, e fica fora do `repr` (ADR 3.7.0001 §2).
"""

from dataclasses import dataclass, field
from decimal import Decimal

from restaurant_hub.features.catalog.application.ports.out.access_guard import Actor
from restaurant_hub.features.catalog.domain.value_objects.identifiers import (
    ProductId,
    TenantId,
    UnitId,
)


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


@dataclass(frozen=True)
class NewPosProduct:
    """Um produto do PDV a cadastrar, com o nome e o grupo que a pessoa conferiu."""

    pos_code: str
    name: str
    group: str | None = None


@dataclass(frozen=True)
class PosProductLink:
    """Um produto do PDV que já está cadastrado sem código."""

    pos_code: str
    product_id: ProductId


@dataclass(frozen=True)
class ImportPosProductsCommand:
    """Confirma a importação: o que cadastrar e o que ligar ao que já existe."""

    actor: Actor = field(repr=False)
    tenant_id: TenantId
    create: tuple[NewPosProduct, ...] = ()
    link: tuple[PosProductLink, ...] = ()


@dataclass(frozen=True)
class EditMenuItemCommand:
    """Substitui os dados de cardápio do produto sobre a versão que o editor viu.

    `expected_version` é 0 quando o editor viu um produto cujo cardápio ninguém gravou. Sem
    defaults, pelo mesmo motivo de `UpdateProductCommand`.
    """

    actor: Actor = field(repr=False)
    tenant_id: TenantId
    product_id: ProductId
    price: Decimal | None
    description: str | None
    position: int
    on_menu: bool
    expected_version: int


@dataclass(frozen=True)
class SetSoldOutCommand:
    """Marca (`True`) ou desmarca o produto como esgotado numa unidade."""

    actor: Actor = field(repr=False)
    tenant_id: TenantId
    unit_id: UnitId
    product_id: ProductId
    sold_out: bool
