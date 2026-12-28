"""Entidade `Product`: o que o restaurante vende (Stage 9.1, ADR 0.0.0034).

É do **restaurante**, não da unidade: o mesmo prato vendido em duas unidades é um produto só.
Preço, ordem e disponibilidade por unidade são do cardápio (Stage 11.3) e não moram aqui.

**Não se apaga, desativa-se** (ADR 9.1.0001). A ficha técnica guarda o id do produto em outro
módulo, sem FK, a venda chega pelo código, e catalog não tem como saber quem o usa.

Entidade **frozen**: a mudança devolve nova instância, revalidada pelo `__post_init__` — que
vale também na leitura do banco. Igualdade por **identidade**.
"""

import dataclasses
from dataclasses import dataclass
from typing import Final

from restaurant_hub.features.catalog.domain.exceptions.errors import (
    InvalidIdentifierError,
    InvalidProductGroupError,
    InvalidProductNameError,
    InvalidProductVersionError,
)
from restaurant_hub.features.catalog.domain.value_objects._text import text_defect
from restaurant_hub.features.catalog.domain.value_objects.identifiers import ProductId, TenantId
from restaurant_hub.features.catalog.domain.value_objects.pos_code import PosCode

MAX_PRODUCT_NAME_LENGTH: Final = 120
MAX_PRODUCT_GROUP_LENGTH: Final = 60

FIRST_VERSION: Final = 1


@dataclass(frozen=True, eq=False)
class Product:
    """Produto vendido do restaurante.

    Attributes:
        id: identidade do produto; é o que os outros módulos guardam.
        tenant_id: o restaurante dono.
        name: nome verbatim, não-vazio. **Não é único**: quem identifica o produto para a
            venda é o código no PDV (ADR 9.1.0001).
        group: rótulo livre ("Bebidas"), ou `None`. Não é entidade: nada além de agrupar a
            lista depende dele.
        pos_code: código no PDV, único no restaurante quando preenchido — inclusive contra
            produto inativo. A unicidade é imposta pelo repositório (L-PR3).
        active: se o produto está à venda.
        version: a versão gravada, para a edição concorrente (ADR 9.1.0001).
    """

    id: ProductId
    tenant_id: TenantId
    name: str
    group: str | None = None
    pos_code: PosCode | None = None
    active: bool = True
    version: int = FIRST_VERSION

    def __post_init__(self) -> None:
        if not self.id.strip():
            raise InvalidIdentifierError("produto")
        if not self.tenant_id.strip():
            raise InvalidIdentifierError("restaurante do produto")
        name_defect = text_defect(self.name, MAX_PRODUCT_NAME_LENGTH)
        if name_defect is not None:
            raise InvalidProductNameError(name_defect)
        if self.group is not None:
            group_defect = text_defect(self.group, MAX_PRODUCT_GROUP_LENGTH)
            if group_defect is not None:
                raise InvalidProductGroupError(group_defect)
        if self.version < FIRST_VERSION:
            raise InvalidProductVersionError(self.version)

    def edit(
        self, *, name: str, group: str | None, pos_code: PosCode | None, active: bool
    ) -> "Product":
        """O mesmo produto com o cadastro substituído por inteiro, na versão seguinte."""
        return dataclasses.replace(
            self,
            name=name,
            group=group,
            pos_code=pos_code,
            active=active,
            version=self.version + 1,
        )

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Product):
            return NotImplemented
        return self.id == other.id

    def __hash__(self) -> int:
        return hash(self.id)
