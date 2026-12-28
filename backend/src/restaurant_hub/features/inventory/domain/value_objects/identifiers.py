"""Identificadores tipados do BC inventory — `NewType` sobre `str`, próprios do BC.

`TenantId` e `UnitId` nomeiam restaurante e unidade, que são de identity: o valor atravessa
a fronteira como texto opaco e cada BC tipa os seus (contrato `bc-independence`).
"""

from typing import NewType

IngredientId = NewType("IngredientId", str)
TenantId = NewType("TenantId", str)
UnitId = NewType("UnitId", str)
