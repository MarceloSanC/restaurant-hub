"""Identificadores tipados do BC catalog.

`NewType` sobre `str`, próprios do BC: catalog não importa os de identity (contrato
`bc-independence`), e o identificador atravessa a fronteira como string opaca. A validação de
não-vazio é da entidade.
"""

from typing import NewType

ProductId = NewType("ProductId", str)
TenantId = NewType("TenantId", str)
UnitId = NewType("UnitId", str)
