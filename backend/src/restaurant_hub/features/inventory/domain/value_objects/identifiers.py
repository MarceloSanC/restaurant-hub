"""Identificadores tipados do BC inventory — `NewType` sobre `str`, próprios do BC.

`TenantId` e `UnitId` nomeiam restaurante e unidade, que são de identity: o valor atravessa
a fronteira como texto opaco e cada BC tipa os seus (contrato `bc-independence`).
"""

from typing import NewType

IngredientId = NewType("IngredientId", str)
TenantId = NewType("TenantId", str)
UnitId = NewType("UnitId", str)
# Do produto vendido, que é de catalog; aqui é texto opaco (ADR 0.0.0034, item 3).
ProductId = NewType("ProductId", str)
