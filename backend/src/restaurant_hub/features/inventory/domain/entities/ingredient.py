"""Entidade Ingredient — o insumo do restaurante e a sua unidade de medida.

Raiz de agregado de escopo **restaurante**: as unidades partilham o mesmo cadastro, e a
ficha técnica (Stage 9.5) o referencia por id. O saldo não mora aqui: é do livro de
lançamentos de cada unidade.

**A unidade de medida não muda.** Todo lançamento está escrito nela; trocá-la reescreveria o
significado do histórico. Insumo cadastrado na medida errada se apaga (enquanto não tem
lançamento) e se cadastra de novo.
"""

import dataclasses
from dataclasses import dataclass

from restaurant_hub.features.inventory.domain.exceptions.errors import (
    InvalidIdentifierError,
    InvalidIngredientNameError,
)
from restaurant_hub.features.inventory.domain.value_objects.identifiers import (
    IngredientId,
    TenantId,
)
from restaurant_hub.features.inventory.domain.value_objects.measure import Measure


@dataclass(frozen=True, eq=False)
class Ingredient:
    """Insumo do restaurante. Igualdade por identidade.

    Attributes:
        id: identidade do insumo.
        tenant_id: o restaurante dono.
        name: nome verbatim (ADR 2.3.0005), único no restaurante.
        measure: a unidade de medida, fixada na criação.
    """

    id: IngredientId
    tenant_id: TenantId
    name: str
    measure: Measure

    def __post_init__(self) -> None:
        if not self.id.strip():
            raise InvalidIdentifierError("insumo")
        if not self.tenant_id.strip():
            raise InvalidIdentifierError("restaurante do insumo")
        if not self.name.strip():
            raise InvalidIngredientNameError("não pode ser vazio")
        if "\x00" in self.name:
            raise InvalidIngredientNameError("não pode conter o byte NUL")

    def rename(self, name: str) -> "Ingredient":
        """O mesmo insumo com outro nome."""
        return dataclasses.replace(self, name=name)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Ingredient):
            return NotImplemented
        return self.id == other.id

    def __hash__(self) -> int:
        return hash(self.id)
