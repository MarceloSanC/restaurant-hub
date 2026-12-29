"""Identificadores tipados do BC ordering — `NewType` sobre `str`, próprios do BC.

`TenantId` e `UnitId` nomeiam restaurante e unidade, que são de identity; `ProductId`, o produto,
que é de catalog. O valor atravessa a fronteira como texto opaco (contrato `bc-independence`).
"""

from typing import NewType

DiningTableId = NewType("DiningTableId", str)
TableServiceId = NewType("TableServiceId", str)
OrderId = NewType("OrderId", str)
ProductId = NewType("ProductId", str)
TenantId = NewType("TenantId", str)
UnitId = NewType("UnitId", str)
