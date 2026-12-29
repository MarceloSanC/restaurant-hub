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
from typing import Final

from restaurant_hub.features.inventory.domain.exceptions.errors import (
    InvalidIdentifierError,
    InvalidIngredientNameError,
)
from restaurant_hub.features.inventory.domain.value_objects.identifiers import (
    IngredientId,
    TenantId,
)
from restaurant_hub.features.inventory.domain.value_objects.measure import Measure

MAX_INGREDIENT_NAME_LENGTH: Final = 120


def _assert_new_name(name: str) -> None:
    if len(name) > MAX_INGREDIENT_NAME_LENGTH:
        raise InvalidIngredientNameError(f"passa de {MAX_INGREDIENT_NAME_LENGTH} caracteres")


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

    @classmethod
    def create(
        cls, *, id: IngredientId, tenant_id: TenantId, name: str, measure: Measure
    ) -> "Ingredient":
        """Insumo novo, com o teto do nome.

        O teto é da entrada, não do construtor: um nome gravado antes dele continua legível (ADR
        0.0.0041).

        Raises:
            InvalidIngredientNameError: nome vazio, longo demais ou com o byte NUL.
        """
        _assert_new_name(name)
        return cls(id=id, tenant_id=tenant_id, name=name, measure=measure)

    def rename(self, name: str) -> "Ingredient":
        """O mesmo insumo com outro nome, no teto do nome novo."""
        _assert_new_name(name)
        return dataclasses.replace(self, name=name)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Ingredient):
            return NotImplemented
        return self.id == other.id

    def __hash__(self) -> int:
        return hash(self.id)
