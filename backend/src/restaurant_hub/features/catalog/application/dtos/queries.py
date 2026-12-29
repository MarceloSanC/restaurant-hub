"""Queries — a entrada dos use cases de leitura do BC catalog."""

from dataclasses import dataclass, field
from typing import Final

from restaurant_hub.features.catalog.application.ports.out.access_guard import Actor
from restaurant_hub.features.catalog.domain.value_objects.identifiers import TenantId, UnitId

# O tamanho da página. O volume real de um cardápio não é medido ainda: 100 é premissa, e 200
# é o teto de uma resposta (ADR 9.1.0001).
DEFAULT_PAGE_SIZE: Final = 100
MAX_PAGE_SIZE: Final = 200


@dataclass(frozen=True)
class ListProductsQuery:
    """Uma página dos produtos do restaurante.

    Attributes:
        include_inactive: traz também os desativados.
        limit: tamanho da página, de 1 a `MAX_PAGE_SIZE`.
        offset: quantos produtos pular, a partir de 0.
    """

    actor: Actor = field(repr=False)
    tenant_id: TenantId
    include_inactive: bool = False
    limit: int = DEFAULT_PAGE_SIZE
    offset: int = 0


@dataclass(frozen=True)
class PreviewPosImportQuery:
    """Os produtos do PDV comparados com o cadastro."""

    actor: Actor = field(repr=False)
    tenant_id: TenantId


@dataclass(frozen=True)
class ListMenuItemsQuery:
    """Uma página dos dados de cardápio, na paginação de `ListProductsQuery`."""

    actor: Actor = field(repr=False)
    tenant_id: TenantId
    include_inactive: bool = False
    limit: int = DEFAULT_PAGE_SIZE
    offset: int = 0


@dataclass(frozen=True)
class GetUnitMenuQuery:
    """O cardápio de uma unidade."""

    actor: Actor = field(repr=False)
    tenant_id: TenantId
    unit_id: UnitId
